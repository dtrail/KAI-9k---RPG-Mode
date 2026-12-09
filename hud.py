import sys, json
scene = ""
actions = []
for i, arg in enumerate(sys.argv):
    if arg == "--scene" and i+1 < len(sys.argv):
        scene = sys.argv[i+1]
    elif arg == "--actions" and i+1 < len(sys.argv):
        try:
            actions = json.loads(sys.argv[i+1])
        except:
            pass
print("HUD SCRIPT READY")
