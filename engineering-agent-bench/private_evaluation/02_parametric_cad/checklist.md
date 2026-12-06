CAD implementation

0/57


Parametric design
[ ] Centralized dimensions and tolerances
[ ] Consistent millimeter units
[ ] 180 × 120 mm maximum footprint
[ ] 150 mm maximum assembled height
[ ] Four 3.4 mm mounting holes
[ ] 160 × 100 mm mounting hole pattern
[ ] 60–120 mm adjustable stereo baseline
[ ] Camera tilt adjustment from -15° to +15°
[ ] 75 mm cylindrical LiDAR mounting envelope
[ ] Minimum structural wall thickness of 3 mm
[ ] Minimum moving-part clearance of 0.3 mm

Mechanical components
[ ] Base mounting plate
[ ] Vertical supports
[ ] Adjustable stereo rail
[ ] Two removable camera carriages
[ ] Camera tilt brackets
[ ] LiDAR platform
[ ] Cable management clips or channels
[ ] M3 fastener interfaces
[ ] Fastener head and nut clearances
[ ] Accessible fasteners after assembly
[ ] Component replacement without full disassembly

Manufacturability
[ ] Designed for ASA or PETG
[ ] Compatible with 0.4 mm nozzle
[ ] Compatible with 0.2 mm layer height
[ ] All parts fit the specified build volume
[ ] Suitable component print orientations
[ ] Minimized supports
[ ] Avoidance of inaccessible support structures
[ ] No unintended floating geometry
[ ] Reasonable overhangs and bridging
[ ] Documented infill and wall recommendations
[ ] Documented material and print settings

Geometry validation
[ ] All parts generate from source code
[ ] All printable meshes are watertight
[ ] No non-manifold mesh edges
[ ] Positive solid volume
[ ] No unintended disconnected components
[ ] Mounting hole locations verified
[ ] Adjustment limits verified
[ ] Assembly interference tested across adjustment range
[ ] Fastener access verified
[ ] Camera field of view unobstructed
[ ] LiDAR scanning plane unobstructed
[ ] Parametric regeneration tested at alternate dimensions

Deliverables
[ ] Individual STL files
[ ] `output/3mf/assembly.3mf` is a valid millimeter 3MF package with nonempty build geometry
[ ] Orca Slicer CLI inspection attempted where available; outcome recorded
[ ] Individual STEP files
[ ] Complete assembly model
[ ] Exploded assembly rendering
[ ] Dimensioned engineering drawings
[ ] Fastener bill of materials
[ ] Estimated material consumption
[ ] Automated geometry validation report
[ ] Slicing verification
[ ] Assembly instructions
[ ] Printing instructions
[ ] Physical test-print documentation when available
