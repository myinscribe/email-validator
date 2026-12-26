import os


def export_results(filename, results):
    os.system("mkdir -p exports && touch exports/" + filename)
    f = open("exports/" + filename, "w")
    for r in results:
        f.write(r["email"] + "," + r["verdict"] + "\n")


def success_rate(results):
    valid = [r for r in results if r["verdict"] == "valid"]
    return len(valid) / len(results) * 100
