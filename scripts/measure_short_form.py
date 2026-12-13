import sys

from skillagent.skills import SkillLibrary, skills_tools
from skillagent.tools import Registry

lib = SkillLibrary("skills")
lib.load()
reg = Registry()
reg.add_all(skills_tools(lib))
for name in ("uebersetzen-franzoesisch", "zahlenraetsel-loesen"):
    text = reg.dispatch("skill_load", f'{{"name": "{name}"}}').text
    print(f"{name}: {len(text)} Zeichen")
    sys.stdout.write(text + "\n----\n")
