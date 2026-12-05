include <dimensions.scad>;

// Starter geometry: complete the modular assembly and export each printable part.
// This file deliberately provides only a base plate; it is not a complete design.
module base_plate() {
    difference() {
        translate([-plate_width/2, -plate_depth/2, 0])
            cube([plate_width, plate_depth, plate_thickness]);
        for (x = [-mount_hole_x_spacing/2, mount_hole_x_spacing/2])
            for (y = [-mount_hole_y_spacing/2, mount_hole_y_spacing/2])
                translate([x, y, -1])
                    cylinder(h=plate_thickness+2, d=mount_hole_diameter, $fn=48);
    }
}

base_plate();
