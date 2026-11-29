#!/bin/bash
# Real Phaya Thai corridor from the original OSM export: Phetchaburi -> Si Ayutthaya -> Yothi/Rang Nam.
# Thailand drives on the LEFT (--lefthand).
netconvert --osm-files ../osm/phaya_thai.osm \
  --keep-edges.in-geo-boundary 100.5288,13.7518,100.5400,13.7628 \
  --keep-edges.by-type highway.primary,highway.primary_link,highway.secondary,highway.secondary_link,highway.tertiary,highway.tertiary_link,highway.unclassified \
  --geometry.remove --ramps.guess --junctions.join --junctions.join-dist 15 \
  --tls.guess-signals --tls.join --tls.discard-simple --tls.default-type static --tls.cycle.time 120 \
  --tls.set cluster_1700516924_1714885728_4087023894_4513866826,272661890,1656007333 \
  --sidewalks.guess --sidewalks.guess.max-speed 22 --crossings.guess --walkingareas --no-turnarounds \
  --remove-edges.isolated --keep-edges.components 1 --output.street-names --proj.utm --lefthand \
  -o street_base.net.xml
# second pass: rebuild signal plans so the zebra crossings get their own green
# (left-hand build already finds all 8 crossings at the two big junctions; crossings.con.xml was only needed for the old right-hand build)
netconvert -s street_base.net.xml --walkingareas --tls.rebuild --tls.cycle.time 120 --lefthand -o street.net.xml
