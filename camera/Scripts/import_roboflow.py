from roboflow import Roboflow
rf = Roboflow(api_key="9KwNBxPpw5POEc5pD195")
project = rf.workspace("midvi").project("arabic-license-plates")
version = project.version(3)
dataset = version.download("yolo26")
                