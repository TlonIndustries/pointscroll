"""Create two Siri shortcuts: "I want to go handsfree now" and "Hands-free off". Then click "Add Shortcut" for each,
and turn on Shortcuts > Settings > Advanced > Allow Running Scripts."""
import os, plistlib, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "shortcuts"); os.makedirs(OUT, exist_ok=True)

def make(name, arg):
    wf = {"WFWorkflowClientVersion": "2302.0.4", "WFWorkflowMinimumClientVersion": 900, "WFWorkflowMinimumClientVersionString": "900",
          "WFWorkflowIcon": {"WFWorkflowIconStartColor": 463140863, "WFWorkflowIconGlyphNumber": 59511},
          "WFWorkflowTypes": [], "WFWorkflowInputContentItemClasses": [], "WFWorkflowImportQuestions": [],
          "WFWorkflowHasShortcutInputVariables": False, "WFQuickActionSurfaces": [],
          "WFWorkflowActions": [{"WFWorkflowActionIdentifier": "is.workflow.actions.runshellscript",
                                 "WFWorkflowActionParameters": {"Script": f"'{HERE}/handsfree.sh' {arg}", "Shell": "/bin/zsh", "InputMode": "to stdin"}}]}
    raw, signed = os.path.join(OUT, name + ".unsigned.shortcut"), os.path.join(OUT, name + ".shortcut")
    plistlib.dump(wf, open(raw, "wb"), fmt=plistlib.FMT_BINARY)
    subprocess.run(["shortcuts", "sign", "--mode", "anyone", "--input", raw, "--output", signed], check=True)
    subprocess.run(["open", signed])

make("I want to go handsfree now", "on")
make("Hands-free off", "off")
print('Click "Add Shortcut" in each window, then say: "Hey Siri, I want to go handsfree now".')
