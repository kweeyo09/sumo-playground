"""Write plans.add.xml: 'sensor' (actuated) and 'lumos' (optimised static) programmes for the 3 real junctions."""
import xml.etree.ElementTree as ET, os
HERE = os.path.dirname(os.path.abspath(__file__))
def phases(net=os.path.join(HERE, "street.net.xml")):
    out = {}
    for tl in ET.parse(net).getroot().iter("tlLogic"):
        out[tl.get("id")] = [(int(float(p.get("duration"))), p.get("state")) for p in tl.iter("phase")]
    return out
def is_green(state): return any(ch in "Gg" for ch in state[:-6]) and "y" not in state
def write(lumos=None, path=os.path.join(HERE, "plans.add.xml"), net=os.path.join(HERE, "street.net.xml")):
    """lumos = {"cycle": C, "green_scale": [..per junction..], "offsets": [..]} ; None keeps 'lumos' = current"""
    P = phases(net); xml = ["<additional>"]
    for i, (tl, ph) in enumerate(sorted(P.items())):
        xml.append(f'  <tlLogic id="{tl}" type="actuated" programID="sensor" offset="0">')
        xml.append('    <param key="detector-gap" value="2.0"/><param key="passing-time" value="2.0"/>')
        for d, s in ph:
            if d >= 20 and is_green(s): xml.append(f'    <phase duration="{d}" minDur="10" maxDur="{int(d * 1.6)}" state="{s}"/>')
            else: xml.append(f'    <phase duration="{d}" state="{s}"/>')
        xml.append("  </tlLogic>")
        L = lumos or {}
        if L.get("type") == "actuated":
            # Lumos v2: sensor lights whose limits were tuned by the computer
            xml.append(f'  <tlLogic id="{tl}" type="actuated" programID="lumos" offset="0">')
            xml.append(f'    <param key="detector-gap" value="{L["gap"]}"/><param key="passing-time" value="{L["gap"]}"/>')
            long_ = [k for k, (d, s) in enumerate(ph) if d >= 20 and is_green(s)]
            for k, (d, s) in enumerate(ph):
                ped_only = not any(ch in "Gg" for ch in s[:-8]) and "G" in s      # all-red-for-cars phase, people only
                prev_ped = k > 0 and not any(ch in "Gg" for ch in ph[k-1][1][:-8]) and "G" in ph[k-1][1]
                if L.get("drop_ped_phase") and (ped_only or (prev_ped and "G" not in s and "g" not in s and "y" not in s)): continue
                if k in long_:
                    mx = L["main_max"] if k == long_[0] else L["side_max"]
                    xml.append(f'    <phase duration="{d}" minDur="{L["min"]}" maxDur="{int(d * mx)}" state="{s}"/>')
                else: xml.append(f'    <phase duration="{d}" state="{s}"/>')
            xml.append("  </tlLogic>"); continue
        off = int(L.get("offsets", [0, 0, 0])[i]) if L else 0
        xml.append(f'  <tlLogic id="{tl}" type="static" programID="lumos" offset="{off}">')
        long_ = [k for k, (d, s) in enumerate(ph) if d >= 20 and is_green(s)]
        for k, (d, s) in enumerate(ph):
            if L and k in long_:
                # first long green = Phaya Thai direction, second = cross street; scale them
                sc = L["main_scale"] if k == long_[0] else L["side_scale"]
                d = max(10, int(round(d * sc)))
            xml.append(f'    <phase duration="{d}" state="{s}"/>')
        xml.append("  </tlLogic>")
    xml.append("</additional>")
    open(path, "w").write("\n".join(xml))
if __name__ == "__main__":
    write(); print(open(os.path.join(HERE, "plans.add.xml")).read()[:1500])
