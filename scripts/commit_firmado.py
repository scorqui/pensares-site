"""Sube a una rama los cambios preparados (git add) como un commit firmado por GitHub.

Usa la mutación GraphQL createCommitOnBranch con el GITHUB_TOKEN del workflow: GitHub crea y firma el commit, así que
aparece como «Verified» (un git push normal desde Actions sale sin firma, «Unverified»).

Uso (dentro de GitHub Actions, después de git add):
    python scripts/commit_firmado.py "mensaje del commit" [rama]
Variables: GITHUB_TOKEN, GITHUB_REPOSITORY (owner/repo; las pone Actions).
Sale con 0 si no hay nada preparado. Reintenta si la rama ha avanzado mientras tanto (cada fichero se sube entero).
"""
import base64, json, os, subprocess, sys, time, urllib.request

MSG = sys.argv[1]
RAMA = sys.argv[2] if len(sys.argv) > 2 else "main"
REPO = os.environ["GITHUB_REPOSITORY"]
TOKEN = os.environ["GITHUB_TOKEN"]
API = os.environ.get("GITHUB_GRAPHQL_URL", "https://api.github.com/graphql")


def git(*a):
    return subprocess.run(["git", *a], check=True, capture_output=True).stdout


def gql(query, variables):
    req = urllib.request.Request(API, data=json.dumps({"query": query, "variables": variables}).encode(),
                                 headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


# cambios preparados: A/M/D/R (las renombradas, como borrado + alta)
altas, bajas = [], []
campos = git("diff", "--cached", "--name-status", "-z", "--no-renames").split(b"\0")
for i in range(0, len(campos) - 1, 2):
    est, ruta = campos[i].decode(), campos[i + 1].decode()
    if est.startswith("D"):
        bajas.append({"path": ruta})
    else:
        altas.append({"path": ruta, "contents": base64.b64encode(git("show", f":{ruta}")).decode()})
if not altas and not bajas:
    print("Sin cambios preparados")
    sys.exit(0)
print(f"{len(altas)} ficheros nuevos o cambiados, {len(bajas)} borrados")

Q_HEAD = "query($o:String!,$n:String!,$r:String!){repository(owner:$o,name:$n){ref(qualifiedName:$r){target{oid}}}}"
Q_COMMIT = ("mutation($i:CreateCommitOnBranchInput!){createCommitOnBranch(input:$i)"
            "{commit{oid url signature{isValid}}}}")
dueno, nombre = REPO.split("/")
for intento in range(1, 5):
    cab = gql(Q_HEAD, {"o": dueno, "n": nombre, "r": f"refs/heads/{RAMA}"})
    oid = cab["data"]["repository"]["ref"]["target"]["oid"]
    tit, _, cuerpo = MSG.partition("\n")
    r = gql(Q_COMMIT, {"i": {
        "branch": {"repositoryNameWithOwner": REPO, "branchName": RAMA},
        "expectedHeadOid": oid,
        "message": {"headline": tit, "body": cuerpo.strip()},
        "fileChanges": {"additions": altas, "deletions": bajas}}})
    if r.get("data") and r["data"].get("createCommitOnBranch"):
        c = r["data"]["createCommitOnBranch"]["commit"]
        print("Commit firmado:", c["oid"], c["url"], "firma válida:", (c.get("signature") or {}).get("isValid"))
        sys.exit(0)
    print(f"Intento {intento} fallido:", json.dumps(r.get("errors"), ensure_ascii=False))
    time.sleep(10 * intento)
sys.exit("No se pudo crear el commit firmado")
