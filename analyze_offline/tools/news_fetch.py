import os
import subprocess

from config import NEWS_DIR, NEWS_REPO, NEWS_CLONE, PROXY


def run(cmd):
    print(" ".join(cmd), flush=True)
    subprocess.check_call(cmd)


def main():
    os.makedirs(NEWS_DIR, exist_ok=True)
    url = "https://github.com/" + NEWS_REPO + ".git"
    net = ["-c", "http.proxy=" + PROXY, "-c", "https.proxy=" + PROXY]
    if os.path.isdir(os.path.join(NEWS_CLONE, ".git")):
        run(["git", "-C", NEWS_CLONE] + net + ["fetch", "--depth", "1", "origin"])
        run(["git", "-C", NEWS_CLONE, "reset", "--hard", "FETCH_HEAD"])
        return
    run(["git"] + net + ["clone", "--depth", "1", "--single-branch", url, NEWS_CLONE])


if __name__ == "__main__":
    main()
