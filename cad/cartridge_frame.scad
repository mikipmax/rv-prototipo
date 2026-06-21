// Cartucho HME paramétrico bipieza — SOLO BANCO, NO USAR EN HUMANOS.
// part="body" (default) o "retainer" para STL; "assembly" solo previsualización.
part = "body";
frontal_area_cm2 = 24;            // área LIBRE efectiva terminal
medium_thickness_mm = 4;
aspect_ratio = 1.5;
corner_radius = 3;                // radio de abertura libre
wall = 1.5;
lip_width = 1.2;
mesh_thickness_mm = 0.25;
stack_compression_mm = 0.15;
retainer_interference_mm = 0.10;  // por lado en sección de enganche
lead_in_clearance_mm = 0.20;      // por lado en punta de inserción
retainer_engagement_mm = 1.2;
fixed_lip_thickness_mm = 0.8;
retainer_lip_thickness_mm = 0.8;
retainer_flange_width_mm = 1.0;
lead_in_mm = 0.3;
cut_tolerance_mm = 0.4;
$fn = 64;

epsilon = 0.03;
target_area_mm2 = frontal_area_cm2 * 100;
opening_height = sqrt((target_area_mm2 + (4 - PI) * corner_radius * corner_radius) / aspect_ratio);
opening_width = aspect_ratio * opening_height;
effective_open_area_mm2 = opening_width * opening_height - (4 - PI) * corner_radius * corner_radius;
effective_open_area_cm2 = effective_open_area_mm2 / 100;
chamber_width = opening_width + 2 * lip_width;
chamber_height = opening_height + 2 * lip_width;
chamber_radius = corner_radius + lip_width;
outer_width = chamber_width + 2 * wall;
outer_height = chamber_height + 2 * wall;
outer_radius = chamber_radius + wall;
stack_gap = medium_thickness_mm + 2 * mesh_thickness_mm - stack_compression_mm;
body_depth = fixed_lip_thickness_mm + stack_gap + retainer_engagement_mm;
plug_tip_width = chamber_width - 2 * lead_in_clearance_mm;
plug_tip_height = chamber_height - 2 * lead_in_clearance_mm;
plug_tip_radius = chamber_radius - lead_in_clearance_mm;
plug_max_width = chamber_width + 2 * retainer_interference_mm;
plug_max_height = chamber_height + 2 * retainer_interference_mm;
plug_max_radius = chamber_radius + retainer_interference_mm;
retainer_flange_width = chamber_width + 2 * retainer_flange_width_mm;
retainer_flange_height = chamber_height + 2 * retainer_flange_width_mm;
retainer_flange_radius = chamber_radius + retainer_flange_width_mm;
retainer_depth = retainer_engagement_mm + retainer_lip_thickness_mm;
cut_width = chamber_width - cut_tolerance_mm;
cut_height = chamber_height - cut_tolerance_mm;

assert(part == "body" || part == "retainer" || part == "assembly", "part inválido");
assert(frontal_area_cm2 > 0, "frontal_area_cm2 debe ser positivo");
assert(medium_thickness_mm > 0, "medium_thickness_mm debe ser positivo");
assert(mesh_thickness_mm > 0, "mesh_thickness_mm debe ser positivo");
assert(aspect_ratio > 0, "aspect_ratio debe ser positivo");
assert(wall >= 1.2, "wall debe ser >= 1.2 mm");
assert(lip_width >= 0.6, "lip_width debe ser >= 0.6 mm");
assert(fixed_lip_thickness_mm >= 0.6, "labio fijo debe ser >= 0.6 mm");
assert(retainer_lip_thickness_mm >= 0.8, "retenedor debe ser >= 0.8 mm");
assert(retainer_interference_mm >= 0.05 && retainer_interference_mm <= 0.20,
       "retainer_interference_mm fuera de 0.05..0.20 mm por lado");
assert(lead_in_clearance_mm >= 0 && lead_in_clearance_mm <= 0.40,
       "lead_in_clearance_mm fuera de rango");
assert(lip_width + retainer_interference_mm >= 0.8,
       "espesor radial del retenedor debe ser >= 0.8 mm");
assert(stack_compression_mm >= 0 &&
       stack_compression_mm <= min(0.30, 2 * mesh_thickness_mm),
       "stack_compression_mm excede allowance axial");
assert(retainer_engagement_mm >= 0.8, "retainer_engagement_mm insuficiente");
assert(corner_radius > 0 && 2 * corner_radius < opening_height,
       "corner_radius inválido para abertura");
assert(lead_in_mm >= 0 && lead_in_mm <= fixed_lip_thickness_mm,
       "lead_in_mm incompatible con labio fijo");
assert(cut_tolerance_mm >= 0 && cut_width > opening_width && cut_height > opening_height,
       "cut_tolerance_mm deja corte inválido");
assert(retainer_flange_width < outer_width && retainer_flange_height < outer_height,
       "flange excede cuerpo");

echo(effective_open_area_cm2=effective_open_area_cm2,
     opening_width=opening_width, opening_height=opening_height,
     chamber_width=chamber_width, chamber_height=chamber_height,
     plug_tip_width=plug_tip_width, plug_tip_height=plug_tip_height,
     plug_max_width=plug_max_width, plug_max_height=plug_max_height,
     retainer_interference_mm=retainer_interference_mm,
     lead_in_clearance_mm=lead_in_clearance_mm,
     stack_gap=stack_gap, stack_compression_mm=stack_compression_mm,
     cut_width=cut_width, cut_height=cut_height,
     body_bbox_x=outer_width, body_bbox_y=outer_height, body_bbox_z=body_depth,
     retainer_bbox_x=retainer_flange_width,
     retainer_bbox_y=retainer_flange_height,
     retainer_bbox_z=retainer_depth);

module rounded_prism(width, height, depth, radius) {
    assert(width > 2 * radius && height > 2 * radius && depth > 0,
           "rounded_prism inválido");
    linear_extrude(height=depth, convexity=10)
        offset(r=radius)
            square([width - 2 * radius, height - 2 * radius], center=true);
}

module rounded_slice(width, height, z, radius) {
    translate([0, 0, z])
        linear_extrude(height=epsilon)
            offset(r=radius)
                square([width - 2 * radius, height - 2 * radius], center=true);
}

module body() {
    difference() {
        rounded_prism(outer_width, outer_height, body_depth, outer_radius);
        // Abertura terminal exacta; área libre no se reduce por labios.
        translate([0, 0, -epsilon])
            rounded_prism(opening_width, opening_height,
                          fixed_lip_thickness_mm - lead_in_mm + 2 * epsilon,
                          corner_radius);
        // Lead-in controlado: transición sin arista viva hacia cámara.
        hull() {
            rounded_slice(opening_width, opening_height,
                          fixed_lip_thickness_mm - lead_in_mm, corner_radius);
            rounded_slice(chamber_width, chamber_height,
                          fixed_lip_thickness_mm + epsilon, chamber_radius);
        }
        translate([0, 0, fixed_lip_thickness_mm])
            rounded_prism(chamber_width, chamber_height,
                          body_depth - fixed_lip_thickness_mm + epsilon,
                          chamber_radius);
    }
}

module retainer() {
    difference() {
        union() {
            // Entrada cónica facilita inserción y protege malla.
            hull() {
                rounded_slice(plug_tip_width, plug_tip_height,
                              0, plug_tip_radius);
                rounded_slice(plug_max_width, plug_max_height,
                              lead_in_mm, plug_max_radius);
            }
            translate([0, 0, lead_in_mm])
                rounded_prism(plug_max_width, plug_max_height,
                              retainer_engagement_mm - lead_in_mm + epsilon,
                              plug_max_radius);
            // Flange exterior continuo: agarre para extracción reversible.
            translate([0, 0, retainer_engagement_mm])
                rounded_prism(retainer_flange_width, retainer_flange_height,
                              retainer_lip_thickness_mm, retainer_flange_radius);
        }
        translate([0, 0, -epsilon])
            rounded_prism(opening_width, opening_height,
                          retainer_depth + 2 * epsilon, corner_radius);
    }
}

if (part == "body") {
    body();
} else if (part == "retainer") {
    retainer();
} else {
    color("LightSteelBlue") body();
    color("Orange", 0.85)
        translate([0, 0, body_depth - retainer_engagement_mm]) retainer();
}
