import json
import math
import struct
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENGINEERING_DIR = ROOT / "sample-data" / "engineering"
MODEL_DIR = ROOT / "sample-data" / "model"


def dxf_pair(code: int, value: str | int | float) -> str:
    return f"{code}\n{value}\n"


class DxfBuilder:
    def __init__(self, layers: list[tuple[str, int]]) -> None:
        self.output = [
            dxf_pair(0, "SECTION"), dxf_pair(2, "HEADER"),
            dxf_pair(9, "$ACADVER"), dxf_pair(1, "AC1015"),
            dxf_pair(9, "$INSUNITS"), dxf_pair(70, 4),
            dxf_pair(9, "$MEASUREMENT"), dxf_pair(70, 1),
            dxf_pair(0, "ENDSEC"),
            dxf_pair(0, "SECTION"), dxf_pair(2, "TABLES"),
            dxf_pair(0, "TABLE"), dxf_pair(2, "LTYPE"), dxf_pair(70, 1),
            dxf_pair(0, "LTYPE"), dxf_pair(100, "AcDbSymbolTableRecord"),
            dxf_pair(100, "AcDbLinetypeTableRecord"), dxf_pair(2, "CONTINUOUS"),
            dxf_pair(70, 0), dxf_pair(3, "Solid line"), dxf_pair(72, 65),
            dxf_pair(73, 0), dxf_pair(40, 0),
            dxf_pair(0, "ENDTAB"),
            dxf_pair(0, "TABLE"), dxf_pair(2, "LAYER"), dxf_pair(70, len(layers) + 1),
        ]
        for layer_name, color in [("0", 7), *layers]:
            self.output.extend([
                dxf_pair(0, "LAYER"), dxf_pair(100, "AcDbSymbolTableRecord"),
                dxf_pair(100, "AcDbLayerTableRecord"), dxf_pair(2, layer_name),
                dxf_pair(70, 0), dxf_pair(62, color), dxf_pair(6, "CONTINUOUS"),
            ])
        self.output.extend([
            dxf_pair(0, "ENDTAB"), dxf_pair(0, "ENDSEC"),
            dxf_pair(0, "SECTION"), dxf_pair(2, "ENTITIES"),
        ])
        self.handle = 0x100

    def polyline(
        self,
        layer: str,
        points: list[tuple[float, float]],
        closed: bool = False,
    ) -> None:
        self.output.extend([
            dxf_pair(0, "LWPOLYLINE"), dxf_pair(5, f"{self.handle:X}"),
            dxf_pair(100, "AcDbEntity"), dxf_pair(8, layer),
            dxf_pair(100, "AcDbPolyline"), dxf_pair(90, len(points)),
            dxf_pair(70, 1 if closed else 0),
        ])
        for x, y in points:
            self.output.extend([dxf_pair(10, x), dxf_pair(20, y)])
        self.handle += 1

    def line(self, layer: str, start: tuple[float, float], end: tuple[float, float]) -> None:
        self.output.extend([
            dxf_pair(0, "LINE"), dxf_pair(5, f"{self.handle:X}"),
            dxf_pair(100, "AcDbEntity"), dxf_pair(8, layer), dxf_pair(100, "AcDbLine"),
            dxf_pair(10, start[0]), dxf_pair(20, start[1]), dxf_pair(30, 0),
            dxf_pair(11, end[0]), dxf_pair(21, end[1]), dxf_pair(31, 0),
        ])
        self.handle += 1

    def text(
        self,
        label: str,
        x: float,
        y: float,
        height: float = 2.2,
        layer: str = "TEXT",
        rotation: float = 0,
    ) -> None:
        self.output.extend([
            dxf_pair(0, "TEXT"), dxf_pair(5, f"{self.handle:X}"),
            dxf_pair(100, "AcDbEntity"), dxf_pair(8, layer), dxf_pair(100, "AcDbText"),
            dxf_pair(10, x), dxf_pair(20, y), dxf_pair(30, 0),
            dxf_pair(40, height), dxf_pair(1, label), dxf_pair(100, "AcDbText"),
            dxf_pair(50, rotation),
        ])
        self.handle += 1

    def rectangle(self, layer: str, left: float, bottom: float, right: float, top: float) -> None:
        self.polyline(
            layer,
            [(left, bottom), (right, bottom), (right, top), (left, top)],
            closed=True,
        )

    def polygon(self, layer: str, points: list[tuple[float, float]]) -> None:
        self.polyline(layer, points, closed=True)

    def circle(self, layer: str, center: tuple[float, float], radius: float, segments: int = 20) -> None:
        points = [
            (
                center[0] + math.cos(math.tau * index / segments) * radius,
                center[1] + math.sin(math.tau * index / segments) * radius,
            )
            for index in range(segments)
        ]
        self.polyline(layer, points, closed=True)

    def finish(self) -> str:
        return "".join([*self.output, dxf_pair(0, "ENDSEC"), dxf_pair(0, "EOF")])


LAYOUT_LAYERS = [
    ("SHEET", 7), ("GRID", 8), ("STRUCTURE", 5), ("DECK", 8),
    ("EQUIPMENT", 1), ("PIPING", 4), ("DIMENSIONS", 3), ("TEXT", 7),
]
PID_LAYERS = [
    ("SHEET", 7), ("PROCESS", 5), ("EQUIPMENT", 4), ("VALVES", 1),
    ("INSTRUMENTATION", 3), ("SIGNALS", 6), ("DIMENSIONS", 8),
    ("TEXT", 7), ("TITLE", 2),
]


def add_title_block(
    drawing: DxfBuilder,
    drawing_title: str,
    drawing_number: str,
    scale: str,
) -> None:
    drawing.rectangle("SHEET", 8, 8, 412, 289)
    drawing.rectangle("SHEET", 12, 12, 408, 285)
    for x in (111, 210, 309):
        drawing.line("SHEET", (x, 12), (x, 285))
    for y in (103, 194):
        drawing.line("SHEET", (12, y), (408, y))
    drawing.rectangle("TITLE", 236, 12, 408, 60)
    for x in (294, 350):
        drawing.line("TITLE", (x, 12), (x, 60))
    for y in (28, 44):
        drawing.line("TITLE", (236, y), (408, y))
    drawing.text("FICTIONAL OFFSHORE DEMONSTRATION FACILITY", 18, 276, 3.2, "TITLE")
    drawing.text(drawing_title, 18, 268, 2.6, "TITLE")
    drawing.text("SYNTHETIC TRAINING SAMPLE - NOT FOR CONSTRUCTION", 18, 260, 2.0, "TITLE")
    drawing.text("PROJECT", 240, 54, 1.6, "TITLE")
    drawing.text("NAOO / NADP-01 DEMONSTRATION", 240, 48, 2.0, "TITLE")
    drawing.text("DRAWING NUMBER", 240, 38, 1.5, "TITLE")
    drawing.text(drawing_number, 240, 31, 2.0, "TITLE")
    drawing.text("REV", 298, 54, 1.5, "TITLE")
    drawing.text("A", 301, 31, 2.2, "TITLE")
    drawing.text("SCALE", 354, 54, 1.5, "TITLE")
    drawing.text(scale, 354, 31, 2.0, "TITLE")
    drawing.text("STATUS: DEMO ONLY", 240, 18, 1.7, "TITLE")
    drawing.text("REVISION", 14, 54, 1.5, "TITLE")
    drawing.text("A  |  2026-12-05  |  INITIAL SYNTHETIC ISSUE", 14, 48, 1.8, "TITLE")
    drawing.text("No real installation, operating limits, or approved engineering basis is represented.", 14, 34, 1.7, "TITLE")
    drawing.text("All tags, dimensions, and arrangements are invented for software demonstration.", 14, 25, 1.7, "TITLE")


def make_dxf() -> str:
    drawing = DxfBuilder(LAYOUT_LAYERS)
    add_title_block(
        drawing,
        "OFFSHORE PROCESS PLATFORM - MAIN DECK GENERAL ARRANGEMENT",
        "NAOO-NADP-GA-001",
        "1:250 (SCHEMATIC)",
    )

    drawing.text("MAIN DECK PLAN - ELEVATION +18.000 (DEMO DATUM)", 25, 248, 2.4, "TITLE")
    x_grid = [52, 102, 152, 202, 252, 302]
    y_grid = [120, 155, 190, 225]
    for index, x in enumerate(x_grid):
        drawing.line("GRID", (x, 110), (x, 237))
        drawing.rectangle("SHEET", x - 2.4, 238, x + 2.4, 242)
        drawing.text(chr(ord("A") + index), x - 0.8, 239, 1.8, "TEXT")
    for index, y in enumerate(y_grid, 1):
        drawing.line("GRID", (42, y), (312, y))
        drawing.rectangle("SHEET", 34, y - 2.4, 38, y + 2.4)
        drawing.text(str(index), 35.2, y - 0.8, 1.8, "TEXT")

    drawing.rectangle("DECK", 45, 115, 309, 230)
    drawing.rectangle("STRUCTURE", 50, 120, 304, 225)
    for x in x_grid[1:-1]:
        for y in (130, 215):
            drawing.rectangle("STRUCTURE", x - 3.5, y - 3.5, x + 3.5, y + 3.5)
        drawing.line("STRUCTURE", (x - 3.5, 133.5), (x + 3.5, 211.5))
        drawing.line("STRUCTURE", (x + 3.5, 133.5), (x - 3.5, 211.5))
    for y in (155, 190):
        drawing.line("STRUCTURE", (50, y), (304, y))

    equipment = [
        ("EQ-PMP-010", 72, 139, 34, 25),
        ("EQ-SEP-020", 128, 169, 38, 35),
        ("FLT-101A", 189, 139, 30, 24),
        ("TK-101", 238, 170, 34, 33),
        ("MOD-UTIL-001", 251, 125, 35, 22),
    ]
    for tag, left, bottom, right_width, top_height in equipment:
        right, top = left + right_width, bottom + top_height
        drawing.rectangle("EQUIPMENT", left, bottom, right, top)
        drawing.line("EQUIPMENT", (left + 3, bottom + 3), (right - 3, top - 3))
        drawing.line("EQUIPMENT", (left + 3, top - 3), (right - 3, bottom + 3))
        drawing.text(tag, left + 1.5, bottom + top_height / 2, 1.8, "TEXT")
    drawing.circle("EQUIPMENT", (88, 151), 5, 16)
    drawing.circle("EQUIPMENT", (147, 186), 8, 20)
    drawing.circle("EQUIPMENT", (204, 151), 5, 16)
    drawing.circle("EQUIPMENT", (255, 186), 7, 20)

    pipe_routes = [
        [(45, 151), (70, 151), (72, 151)],
        [(106, 151), (119, 151), (119, 186), (127, 186)],
        [(166, 186), (181, 186), (181, 151), (188, 151)],
        [(219, 151), (231, 151), (231, 186), (237, 186)],
        [(272, 186), (296, 186), (309, 186)],
        [(102, 125), (114, 125), (114, 139)],
    ]
    for route in pipe_routes:
        drawing.polyline("PIPING", route)
    drawing.text("6in-SW-001-A1B", 48, 155, 1.7, "TEXT")
    drawing.text("4in-SW-002-A1B", 167, 190, 1.7, "TEXT")
    drawing.text("2in-UTIL-011-A1B", 225, 190, 1.7, "TEXT")
    drawing.text("TO UTILITY HEADER", 277, 190, 1.7, "TEXT")

    drawing.polyline("STRUCTURE", [(294, 120), (304, 120), (304, 132), (294, 132)], closed=True)
    drawing.polyline("STRUCTURE", [(296, 121), (302, 131), (296, 121)])
    drawing.text("STAIR TOWER", 276, 113, 1.7, "TEXT")
    drawing.line("DIMENSIONS", (45, 107), (309, 107))
    for x in (45, 309):
        drawing.line("DIMENSIONS", (x, 104), (x, 110))
    drawing.text("26400 (SYNTHETIC GRID EXTENT)", 130, 104, 1.7, "DIMENSIONS")
    drawing.line("DIMENSIONS", (319, 115), (319, 230))
    for y in (115, 230):
        drawing.line("DIMENSIONS", (316, y), (322, y))
    drawing.text("11500", 322, 171, 1.7, "DIMENSIONS", 90)

    drawing.text("GENERAL NOTES", 320, 246, 2.2, "TITLE")
    notes = [
        "1. FICTIONAL EQUIPMENT AND DECK ARRANGEMENT.",
        "2. GRID AND DIMENSIONS ARE DISPLAY EXAMPLES ONLY.",
        "3. VERIFY ALL CLEARANCES AGAINST AN APPROVED MODEL.",
        "4. PIPE ROUTES ARE SCHEMATIC; NO DESIGN BASIS.",
        "5. NOT VALID FOR CONSTRUCTION OR OPERATIONS.",
    ]
    for index, note in enumerate(notes):
        drawing.text(note, 320, 238 - index * 7, 1.7, "TEXT")
    drawing.text("N", 359, 207, 2.5, "TITLE")
    drawing.line("SHEET", (360, 178), (360, 202))
    drawing.polygon("SHEET", [(360, 205), (356, 197), (364, 197)])
    drawing.text("SYMBOLS / KEY", 320, 155, 2.0, "TITLE")
    drawing.line("PIPING", (321, 146), (344, 146))
    drawing.text("PROCESS ROUTE (SCHEMATIC)", 348, 145, 1.5, "TEXT")
    drawing.rectangle("EQUIPMENT", 321, 132, 344, 140)
    drawing.text("EQUIPMENT ENVELOPE", 348, 134, 1.5, "TEXT")
    drawing.text("GRID SYSTEM", 321, 119, 1.5, "TEXT")
    drawing.line("GRID", (321, 116), (344, 116))
    return drawing.finish()


def make_pid_dxf() -> str:
    drawing = DxfBuilder(PID_LAYERS)
    add_title_block(
        drawing,
        "SEAWATER LIFT & UTILITY DISTRIBUTION - P&ID",
        "NAOO-NADP-PID-001",
        "NTS (SCHEMATIC)",
    )
    drawing.text("PROCESS FLOW: INTAKE -> DUTY / STANDBY PUMPS -> DUPLEX FILTER -> UTILITY HEADER", 20, 249, 2.2, "TITLE")

    def valve(x: float, y: float, tag: str, kind: str = "manual") -> None:
        drawing.polygon("VALVES", [(x - 5, y - 4), (x, y), (x - 5, y + 4)])
        drawing.polygon("VALVES", [(x + 5, y - 4), (x, y), (x + 5, y + 4)])
        drawing.line("VALVES", (x, y + 4), (x, y + 9))
        if kind == "control":
            drawing.rectangle("VALVES", x - 4, y + 9, x + 4, y + 15)
        drawing.text(tag, x - 8, y - 10, 1.7, "TEXT")

    def pump(x: float, y: float, tag: str, service: str) -> None:
        drawing.circle("EQUIPMENT", (x, y), 9, 20)
        drawing.polygon("EQUIPMENT", [(x - 3, y - 5), (x + 5, y), (x - 3, y + 5)])
        drawing.text(tag, x - 12, y - 15, 1.8, "TEXT")
        drawing.text(service, x - 14, y - 21, 1.5, "TEXT")

    def instrument(x: float, y: float, tag: str, bubble: str) -> None:
        drawing.circle("INSTRUMENTATION", (x, y), 7, 16)
        drawing.text(bubble, x - 2.6, y - 1.2, 1.7, "TEXT")
        drawing.text(tag, x - 10, y + 9, 1.6, "TEXT")

    def flow_arrow(x: float, y: float, direction: int = 1) -> None:
        drawing.polygon(
            "PROCESS",
            [(x - 4 * direction, y - 3), (x, y), (x - 4 * direction, y + 3)],
        )

    # Main suction and discharge headers; the lower train is a standby branch.
    drawing.line("PROCESS", (28, 178), (62, 178))
    drawing.line("PROCESS", (62, 178), (82, 178))
    drawing.line("PROCESS", (82, 178), (102, 178))
    drawing.line("PROCESS", (122, 178), (148, 178))
    drawing.line("PROCESS", (158, 178), (186, 178))
    drawing.line("PROCESS", (206, 178), (231, 178))
    drawing.line("PROCESS", (241, 178), (275, 178))
    drawing.line("PROCESS", (275, 178), (324, 178))
    drawing.line("PROCESS", (344, 178), (388, 178))
    for x in (47, 74, 137, 172, 221, 261, 365):
        flow_arrow(x, 178)
    drawing.text("SEA WATER INTAKE", 22, 188, 1.8, "TEXT")
    drawing.text("6in-SW-001-A1B", 42, 185, 1.7, "TEXT")
    drawing.text("6in-SW-002-A1B", 160, 185, 1.7, "TEXT")
    drawing.text("4in-SW-003-A1B", 284, 185, 1.7, "TEXT")
    drawing.text("TO UTILITY USERS", 350, 188, 1.8, "TEXT")

    # Duty pump train and parallel standby pump.
    drawing.line("PROCESS", (62, 178), (62, 126))
    drawing.line("PROCESS", (62, 126), (82, 126))
    drawing.line("PROCESS", (102, 126), (122, 126))
    drawing.line("PROCESS", (122, 126), (122, 178))
    pump(92, 178, "EQ-PMP-010", "DUTY")
    pump(92, 126, "P-101B", "STANDBY")
    valve(70, 178, "XV-101")
    valve(132, 178, "CV-101", "control")
    valve(70, 126, "XV-102")
    valve(114, 126, "CV-102", "control")
    drawing.line("PROCESS", (62, 126), (62, 112))
    drawing.line("PROCESS", (62, 112), (122, 112))
    drawing.line("PROCESS", (122, 112), (122, 126))
    drawing.text("DUTY / STANDBY PUMP PAIR", 73, 101, 1.7, "TEXT")

    # Duplex filter, bypass, and separator equipment symbols.
    drawing.rectangle("EQUIPMENT", 186, 164, 206, 192)
    drawing.circle("EQUIPMENT", (186, 178), 5, 12)
    drawing.circle("EQUIPMENT", (206, 178), 5, 12)
    drawing.line("EQUIPMENT", (193, 169), (199, 187))
    drawing.line("EQUIPMENT", (193, 187), (199, 169))
    drawing.text("FLT-101A/B", 187, 157, 1.8, "TEXT")
    drawing.text("DUPLEX FILTER", 185, 151, 1.5, "TEXT")
    drawing.line("PROCESS", (172, 178), (172, 210))
    drawing.line("PROCESS", (172, 210), (221, 210))
    drawing.line("PROCESS", (221, 210), (221, 178))
    valve(196, 210, "XV-103")
    drawing.text("FILTER BYPASS", 185, 218, 1.6, "TEXT")

    drawing.rectangle("EQUIPMENT", 324, 164, 344, 192)
    drawing.circle("EQUIPMENT", (334, 192), 5, 12)
    drawing.line("EQUIPMENT", (328, 170), (340, 170))
    drawing.line("EQUIPMENT", (328, 176), (340, 176))
    drawing.line("EQUIPMENT", (328, 182), (340, 182))
    drawing.text("EQ-SEP-020", 321, 157, 1.8, "TEXT")
    drawing.text("UTILITY KO POT", 322, 151, 1.5, "TEXT")
    drawing.line("PROCESS", (334, 164), (334, 142))
    drawing.line("PROCESS", (334, 142), (356, 142))
    drawing.line("PROCESS", (356, 142), (356, 178))
    valve(356, 161, "XV-104")

    # Pressure, flow, and differential-pressure indication / control loops.
    instrument(156, 207, "PT-101", "PT")
    drawing.line("PROCESS", (156, 178), (156, 200))
    instrument(245, 207, "FT-101", "FT")
    drawing.line("PROCESS", (245, 178), (245, 200))
    instrument(230, 229, "FIC-101", "FIC")
    drawing.line("SIGNALS", (230, 222), (230, 214))
    drawing.line("SIGNALS", (230, 214), (221, 214))
    instrument(282, 151, "PDT-101", "PDT")
    drawing.line("PROCESS", (282, 178), (282, 158))
    drawing.line("PROCESS", (282, 158), (282, 151))
    drawing.line("PROCESS", (275, 178), (282, 178))
    instrument(308, 224, "PSV-101", "PSV")
    drawing.line("PROCESS", (308, 178), (308, 217))
    drawing.line("PROCESS", (308, 217), (308, 224))

    # Off-page references and drawing key.
    drawing.rectangle("SHEET", 14, 172, 28, 184)
    drawing.text("A", 18, 176, 2.4, "TITLE")
    drawing.rectangle("SHEET", 388, 172, 402, 184)
    drawing.text("B", 392, 176, 2.4, "TITLE")
    drawing.text("FROM SEA CHEST", 14, 163, 1.5, "TEXT")
    drawing.text("TO UTILITY USERS", 363, 163, 1.5, "TEXT")

    drawing.text("DESIGN NOTES", 24, 95, 1.8, "TITLE")
    drawing.text("1. FICTIONAL PROCESS SCHEMATIC FOR UI / WORKFLOW DEMONSTRATION ONLY.", 24, 88, 1.5, "TEXT")
    drawing.text("2. TAGS AND RELATIONSHIPS ARE INVENTED; NO REAL FACILITY IS REPRESENTED.", 24, 81, 1.5, "TEXT")
    drawing.text("3. NO DESIGN PRESSURES, MATERIALS, SIZING, OR CONTROL NARRATIVE ARE DEFINED.", 24, 74, 1.5, "TEXT")
    drawing.text("4. NOT FOR CONSTRUCTION, PROCUREMENT, COMMISSIONING, OR OPERATIONS.", 24, 67, 1.5, "TEXT")

    drawing.text("LEGEND", 254, 95, 2.0, "TITLE")
    drawing.circle("EQUIPMENT", (261, 86), 4, 12)
    drawing.text("CENTRIFUGAL PUMP", 269, 85, 1.5, "TEXT")
    drawing.polygon("VALVES", [(257, 73), (262, 77), (257, 81)])
    drawing.polygon("VALVES", [(267, 73), (262, 77), (267, 81)])
    drawing.text("MANUAL ISOLATION VALVE", 274, 76, 1.5, "TEXT")
    drawing.circle("INSTRUMENTATION", (261, 67), 4, 12)
    drawing.text("FIELD INSTRUMENT", 269, 66, 1.5, "TEXT")
    drawing.line("SIGNALS", (343, 67), (358, 67))
    drawing.text("SIGNAL", 361, 66, 1.5, "TEXT")
    return drawing.finish()


def box_geometry() -> tuple[list[float], list[float]]:
    faces = [
        (((-0.5, -0.5, 0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (-0.5, 0.5, 0.5)), (0, 0, 1)),
        (((-0.5, -0.5, -0.5), (-0.5, 0.5, -0.5), (0.5, 0.5, -0.5), (0.5, -0.5, -0.5)), (0, 0, -1)),
        (((0.5, -0.5, 0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (0.5, 0.5, 0.5)), (1, 0, 0)),
        (((-0.5, -0.5, -0.5), (-0.5, -0.5, 0.5), (-0.5, 0.5, 0.5), (-0.5, 0.5, -0.5)), (-1, 0, 0)),
        (((-0.5, 0.5, 0.5), (0.5, 0.5, 0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5)), (0, 1, 0)),
        (((-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, -0.5, 0.5), (-0.5, -0.5, 0.5)), (0, -1, 0)),
    ]
    positions: list[float] = []
    normals: list[float] = []
    for corners, normal in faces:
        for index in (0, 1, 2, 0, 2, 3):
            positions.extend(corners[index])
            normals.extend(normal)
    return positions, normals


def cylinder_geometry(segments: int = 20) -> tuple[list[float], list[float]]:
    positions: list[float] = []
    normals: list[float] = []
    for index in range(segments):
        angle_a = math.tau * index / segments
        angle_b = math.tau * (index + 1) / segments
        a = (math.cos(angle_a) * 0.5, -0.5, math.sin(angle_a) * 0.5)
        b = (math.cos(angle_b) * 0.5, -0.5, math.sin(angle_b) * 0.5)
        c = (math.cos(angle_b) * 0.5, 0.5, math.sin(angle_b) * 0.5)
        d = (math.cos(angle_a) * 0.5, 0.5, math.sin(angle_a) * 0.5)
        normal_a = (math.cos(angle_a), 0, math.sin(angle_a))
        normal_b = (math.cos(angle_b), 0, math.sin(angle_b))
        for vertex, normal in ((a, normal_a), (b, normal_b), (c, normal_b), (a, normal_a), (c, normal_b), (d, normal_a)):
            positions.extend(vertex)
            normals.extend(normal)
        for vertex in ((0, -0.5, 0), b, a):
            positions.extend(vertex)
            normals.extend((0, -1, 0))
        for vertex in ((0, 0.5, 0), d, c):
            positions.extend(vertex)
            normals.extend((0, 1, 0))
    return positions, normals


def make_glb() -> bytes:
    binary = bytearray()
    buffer_views: list[dict] = []
    accessors: list[dict] = []
    meshes: list[dict] = []
    materials = [
        {"name": "Galvanized structural steel", "pbrMetallicRoughness": {"baseColorFactor": [0.53, 0.62, 0.68, 1], "metallicFactor": 0.48, "roughnessFactor": 0.55}},
        {"name": "Blue process equipment", "pbrMetallicRoughness": {"baseColorFactor": [0.16, 0.39, 0.62, 1], "metallicFactor": 0.25, "roughnessFactor": 0.62}},
        {"name": "Safety yellow", "pbrMetallicRoughness": {"baseColorFactor": [0.92, 0.58, 0.12, 1], "metallicFactor": 0.12, "roughnessFactor": 0.58}},
        {"name": "Process vessel steel", "pbrMetallicRoughness": {"baseColorFactor": [0.70, 0.74, 0.76, 1], "metallicFactor": 0.52, "roughnessFactor": 0.45}},
    ]

    def add_geometry(positions: list[float], normals: list[float], material: int, name: str) -> int:
        while len(binary) % 4:
            binary.append(0)
        position_offset = len(binary)
        binary.extend(struct.pack(f"<{len(positions)}f", *positions))
        position_view = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": position_offset, "byteLength": len(positions) * 4, "target": 34962})
        position_accessor = len(accessors)
        point_count = len(positions) // 3
        accessors.append({
            "bufferView": position_view,
            "componentType": 5126,
            "count": point_count,
            "type": "VEC3",
            "min": [min(positions[offset::3]) for offset in range(3)],
            "max": [max(positions[offset::3]) for offset in range(3)],
        })

        while len(binary) % 4:
            binary.append(0)
        normal_offset = len(binary)
        binary.extend(struct.pack(f"<{len(normals)}f", *normals))
        normal_view = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": normal_offset, "byteLength": len(normals) * 4, "target": 34962})
        normal_accessor = len(accessors)
        accessors.append({"bufferView": normal_view, "componentType": 5126, "count": point_count, "type": "VEC3"})

        mesh_index = len(meshes)
        meshes.append({
            "name": name,
            "primitives": [{
                "attributes": {"POSITION": position_accessor, "NORMAL": normal_accessor},
                "material": material,
                "mode": 4,
            }],
        })
        return mesh_index

    cube_positions, cube_normals = box_geometry()
    cube_meshes = [
        add_geometry(cube_positions, cube_normals, index, f"Box mesh {index + 1}")
        for index in range(3)
    ]
    cylinder_mesh = add_geometry(*cylinder_geometry(), 3, "Vessel mesh")
    nodes: list[dict] = []

    def add_box(name: str, position: tuple[float, float, float], scale: tuple[float, float, float], material: int = 0, rotation: tuple[float, float, float, float] | None = None) -> None:
        node = {"name": name, "mesh": cube_meshes[material], "translation": list(position), "scale": list(scale)}
        if rotation:
            node["rotation"] = list(rotation)
        nodes.append(node)

    def add_vessel(name: str, position: tuple[float, float, float], scale: tuple[float, float, float]) -> None:
        nodes.append({"name": name, "mesh": cylinder_mesh, "translation": list(position), "scale": list(scale)})

    def rotated_x(degrees: float) -> tuple[float, float, float, float]:
        angle = math.radians(degrees) / 2
        return math.sin(angle), 0, 0, math.cos(angle)

    def rotated_z(degrees: float) -> tuple[float, float, float, float]:
        angle = math.radians(degrees) / 2
        return 0, 0, math.sin(angle), math.cos(angle)

    for index, (x, z) in enumerate(((-4.5, -3.5), (4.5, -3.5), (4.5, 3.5), (-4.5, 3.5)), 1):
        add_box(f"JKT-LEG-{index:02d}", (x, 3.7, z), (0.5, 7.4, 0.5))
    for y in (1.4, 3.6, 5.8):
        add_box(f"JKT-XBRACE-F-{y:.1f}", (0, y, -3.5), (0.16, 8.6, 0.16), rotation=rotated_z(32))
        add_box(f"JKT-XBRACE-B-{y:.1f}", (0, y, 3.5), (0.16, 8.6, 0.16), rotation=rotated_z(-32))
        add_box(f"JKT-XBRACE-L-{y:.1f}", (-4.5, y, 0), (0.16, 7.0, 0.16), rotation=rotated_x(32))
        add_box(f"JKT-XBRACE-R-{y:.1f}", (4.5, y, 0), (0.16, 7.0, 0.16), rotation=rotated_x(-32))

    for level, center_y in (("LOWER", 7.6), ("MAIN", 10.0), ("UPPER", 12.5)):
        add_box(f"DECK-{level}-SLAB", (0, center_y, 0), (11.4, 0.38, 8.8))
        for x in (-5.35, 5.35):
            add_box(f"DECK-{level}-GIRDER-X-{x}", (x, center_y - 0.32, 0), (0.22, 0.34, 8.5))
        for z in (-4.15, 4.15):
            add_box(f"DECK-{level}-GIRDER-Z-{z}", (0, center_y - 0.32, z), (10.8, 0.34, 0.22))

    for x in (-5.25, 5.25):
        for z in (-4.0, 4.0):
            add_box(f"RAIL-POST-{x}-{z}", (x, 10.7, z), (0.13, 1.0, 0.13), 2)
    for z in (-4.0, 4.0):
        add_box(f"RAIL-LONG-{z}", (0, 11.05, z), (10.5, 0.12, 0.12), 2)
    for x in (-5.25, 5.25):
        add_box(f"RAIL-CROSS-{x}", (x, 11.05, 0), (0.12, 0.12, 8.0), 2)

    add_box("MOD-UTIL-001", (-3.2, 11.45, -1.6), (3.0, 2.2, 2.6), 1)
    add_box("EQ-PMP-010", (-2.8, 10.55, 1.7), (1.8, 0.9, 1.3), 2)
    add_box("EQ-PMP-010-MOTOR", (-2.2, 10.75, 1.7), (0.65, 0.55, 0.65), 1)
    add_vessel("EQ-SEP-020", (2.1, 11.7, -0.7), (1.25, 3.0, 1.25))
    add_vessel("TK-101", (3.9, 11.15, 2.1), (0.9, 1.9, 0.9))
    add_box("MOD-CONTROL-001", (0.8, 13.45, 0.0), (3.3, 1.25, 2.6), 1)
    add_box("FLARE-STACK", (4.7, 14.0, -3.0), (0.4, 3.2, 0.4), 2)
    add_box("FLARE-BOOM", (3.4, 15.55, -3.0), (2.8, 0.2, 0.2), 2, rotated_z(-15))
    add_box("CRANE-MAST", (-4.2, 13.0, 2.8), (0.4, 3.0, 0.4), 2)
    add_box("CRANE-BOOM", (-2.6, 14.5, 2.8), (3.2, 0.22, 0.22), 2, rotated_z(-12))

    scene = {
        "asset": {"version": "2.0", "generator": "OFI-AIP synthetic platform sample generator"},
        "scene": 0,
        "scenes": [{"name": "NAOO Fictional Demonstration Platform", "nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": buffer_views,
        "accessors": accessors,
    }
    json_chunk = json.dumps(scene, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    json_chunk += b" " * ((4 - len(json_chunk) % 4) % 4)
    binary_chunk = bytes(binary) + b"\x00" * ((4 - len(binary) % 4) % 4)
    total_length = 12 + 8 + len(json_chunk) + 8 + len(binary_chunk)
    return b"glTF" + struct.pack("<II", 2, total_length) + struct.pack("<I4s", len(json_chunk), b"JSON") + json_chunk + struct.pack("<I4s", len(binary_chunk), b"BIN\x00") + binary_chunk


def main() -> None:
    ENGINEERING_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    dxf_path = ENGINEERING_DIR / "naoo_demo_platform_layout.dxf"
    pid_path = ENGINEERING_DIR / "naoo_demo_seawater_pid.dxf"
    glb_path = MODEL_DIR / "naoo_demo_platform.glb"
    dxf_path.write_text(make_dxf(), encoding="ascii", newline="")
    pid_path.write_text(make_pid_dxf(), encoding="ascii", newline="")
    glb_path.write_bytes(make_glb())
    print(f"Generated {dxf_path.relative_to(ROOT)}")
    print(f"Generated {pid_path.relative_to(ROOT)}")
    print(f"Generated {glb_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
