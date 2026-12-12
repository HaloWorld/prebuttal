"""Run the complete offline suites with the archived v1.2.0 import path."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from .base import OUT,ROOT,path,pins,certify


def main():
    pins()
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=path("tmp")) as legacy:
        data=subprocess.check_output(["git","archive","v1.2.0","publication_review"],cwd=ROOT)
        subprocess.run(["tar","-x","-C",legacy],input=data,check=True)
        env={k:v for k,v in os.environ.items() if not k.startswith(("OPENAI_","AZURE_OPENAI_"))}
        env.update(PYTHONPATH=os.pathsep.join([legacy,str(ROOT/"local/reliability-audit-v1/deps"),str(ROOT/"local/history-expand/h5lib")]),
                   PYTHONDONTWRITEBYTECODE="1",PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",TMPDIR=str(path("tmp")))
        subprocess.run([sys.executable,"-B","-m","pytest","-p","no:cacheprovider","-q","tests/",
                "evaluation/fulltext_ruler/","--junitxml="+str(path("offline.xml"))],
                cwd=ROOT,env=env,check=True)
    path("offline.xml").replace(path("tests.xml"))
    certify()


if __name__=="__main__":main()
