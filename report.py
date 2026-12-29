import subprocess


def load_report(path):
    with open(path) as f:
        return json.load(f)


def compress_report(path):
    subprocess.run("gzip " + path, shell=True)
