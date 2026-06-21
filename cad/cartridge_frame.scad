// Marco paramétrico para cartucho HME — SOLO BANCO, NO USAR EN HUMANOS.
// Unidades: milímetros, salvo frontal_area_cm2.
frontal_area_cm2 = 24;
medium_thickness_mm = 4;
aspect_ratio = 1.5;
wall = 1.5;
mesh_clearance = 0.4;
retention_lip = 0.8;
corner_radius = 3;
$fn = 48;

epsilon = 0.05;
area_mm2 = frontal_area_cm2 * 100;
flow_width = sqrt(area_mm2 * aspect_ratio);
flow_height = sqrt(area_mm2 / aspect_ratio);
outer_width = flow_width + 2 * wall;
outer_height = flow_height + 2 * wall;
usable_depth = medium_thickness_mm + 2 * mesh_clearance;
total_depth = usable_depth + 2 * retention_lip;
lip_open_width = flow_width - 2 * retention_lip;
lip_open_height = flow_height - 2 * retention_lip;
inner_radius = max(0.25, corner_radius - wall);
lip_radius = max(0.25, inner_radius - retention_lip);

assert(frontal_area_cm2 > 0, "frontal_area_cm2 debe ser positivo");
assert(medium_thickness_mm > 0, "medium_thickness_mm debe ser positivo");
assert(aspect_ratio > 0, "aspect_ratio debe ser positivo");
assert(wall > 0, "wall debe ser positivo");
assert(mesh_clearance >= 0, "mesh_clearance no puede ser negativo");
assert(retention_lip > 0, "retention_lip debe ser positivo");
assert(corner_radius > 0, "corner_radius debe ser positivo");
assert(corner_radius > wall, "corner_radius debe superar wall");
assert(2 * corner_radius < min(outer_width, outer_height), "corner_radius demasiado grande");
assert(lip_open_width > 2 * lip_radius && lip_open_height > 2 * lip_radius,
       "retention_lip deja abertura inválida");

echo(frontal_area_cm2=frontal_area_cm2,
     medium_thickness_mm=medium_thickness_mm,
     flow_width=flow_width,
     flow_height=flow_height,
     outer_width=outer_width,
     outer_height=outer_height,
     usable_depth=usable_depth,
     total_depth=total_depth);

module rounded_prism(width, height, depth, radius) {
    linear_extrude(height=depth, convexity=10)
        offset(r=radius)
            square([width - 2 * radius, height - 2 * radius], center=true);
}

// Pieza única imprimible: pared exterior + labios mecánicos integrados.
difference() {
    rounded_prism(outer_width, outer_height, total_depth, corner_radius);

    // Cámara útil: medio HME + holgura para dos mallas.
    translate([0, 0, retention_lip - epsilon])
        rounded_prism(flow_width, flow_height, usable_depth + 2 * epsilon, inner_radius);

    // Aberturas terminales; dejan labios de retención reversibles.
    translate([0, 0, -epsilon])
        rounded_prism(lip_open_width, lip_open_height,
                      retention_lip + 2 * epsilon, lip_radius);
    translate([0, 0, retention_lip + usable_depth - epsilon])
        rounded_prism(lip_open_width, lip_open_height,
                      retention_lip + 2 * epsilon, lip_radius);
}
