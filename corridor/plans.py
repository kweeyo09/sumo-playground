"""Signal plans for the 4 junctions.
today      : what the net ships with: the same 120 s timer at every junction, equal time each way, no coordination
responsive : SUMO 'actuated' control: loop detectors stretch or cut each green depending on who is waiting
ai         : a fixed plan chosen by search (optimise.py): cycle, main-road share and offsets (green wave)
"""
import xml.etree.ElementTree as ET

def base_phases(net="corridor.net.xml"):
    root = ET.parse(net).getroot()
    out = {}
    for tl in root.iter("tlLogic"):
        out[tl.get("id")] = [p.get("state") for p in tl.iter("phase")]
    return out   # 6 states: mainG, mainG-ped-off, mainY, sideG, sideG-ped-off, sideY

def write_programs(ai=None, path="plans.add.xml"):
    """ai = dict(cycle=..., main_share=..., offsets=[o1..o4])"""
    ph = base_phases()
    xml = ["<additional>"]
    for tl, st in ph.items():
        # demand-responsive (actuated): greens can stretch from min to max with detectors
        xml.append(f'  <tlLogic id="{tl}" type="actuated" programID="responsive" offset="0">')
        xml.append('    <param key="detector-gap" value="2.0"/><param key="passing-time" value="2.0"/>')
        xml.append(f'    <phase duration="40" minDur="15" maxDur="80" state="{st[0]}"/>')
        xml.append(f'    <phase duration="6" state="{st[1]}"/><phase duration="4" state="{st[2]}"/>')
        xml.append(f'    <phase duration="25" minDur="10" maxDur="45" state="{st[3]}"/>')
        xml.append(f'    <phase duration="6" state="{st[4]}"/><phase duration="4" state="{st[5]}"/>')
        xml.append("  </tlLogic>")
    if ai:
        C, share = ai["cycle"], ai["main_share"]
        green = C - 20                      # 2 x (6 s ped-clearance + 4 s yellow)
        gm = max(12, round(green * share)); gs = max(10, green - gm)
        for i, (tl, st) in enumerate(sorted(ph.items())):
            off = round(ai["offsets"][i]) % C
            xml.append(f'  <tlLogic id="{tl}" type="static" programID="ai" offset="{off}">')
            xml.append(f'    <phase duration="{gm}" state="{st[0]}"/><phase duration="6" state="{st[1]}"/><phase duration="4" state="{st[2]}"/>')
            xml.append(f'    <phase duration="{gs}" state="{st[3]}"/><phase duration="6" state="{st[4]}"/><phase duration="4" state="{st[5]}"/>')
            xml.append("  </tlLogic>")
    xml.append("</additional>")
    open(path, "w").write("\n".join(xml))
