import json
import os
from pathlib import Path


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    os.environ["MPLBACKEND"] = "Agg"
    notebook = json.loads(Path("embeddings.ipynb").read_text(encoding="utf-8"))

    scope = {}
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            code = "".join(cell["source"])
            exec(compile(code, cell["id"], "exec"), scope)

    scope["loss_fig"].savefig("loss.png", dpi=150, bbox_inches="tight")
    scope["fig"].savefig("clusters.png", dpi=150, bbox_inches="tight")
    print("\nГрафики сохранены в embeddings/loss.png и embeddings/clusters.png")
