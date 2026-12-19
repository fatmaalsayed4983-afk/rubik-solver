import math
import sys
import pygame

pygame.init()

screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
W, H = screen.get_size()
pygame.display.set_caption("Rubik Solver 3D")
clock = pygame.time.Clock()

try:
    import kociemba
except ImportError:
    kociemba = None

FACES = ("U", "R", "F", "D", "L", "B")

COLORS = {
    "U": (240, 240, 240),
    "R": (220, 30, 40),
    "F": (30, 170, 70),
    "D": (245, 205, 30),
    "L": (245, 125, 25),
    "B": (35, 90, 210),
}

NAMES = {
    "U": "WHITE",
    "R": "RED",
    "F": "GREEN",
    "D": "YELLOW",
    "L": "ORANGE",
    "B": "BLUE",
}


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def rotate_vector(v, axis, q):
    along = dot(axis, v)
    perpendicular = cross(axis, v)

    return tuple(
        round(axis[i] * along + q * perpendicular[i])
        for i in range(3)
    )


def build_stickers():
    result = []

    for face in FACES:
        for row in range(3):
            for col in range(3):
                if face == "U":
                    p = (col - 1, 1, row - 1)
                    n = (0, 1, 0)
                    right = (1, 0, 0)
                    up = (0, 0, -1)
                elif face == "R":
                    p = (1, 1 - row, 1 - col)
                    n = (1, 0, 0)
                    right = (0, 0, -1)
                    up = (0, 1, 0)
                elif face == "F":
                    p = (col - 1, 1 - row, 1)
                    n = (0, 0, 1)
                    right = (1, 0, 0)
                    up = (0, 1, 0)
                elif face == "D":
                    p = (col - 1, -1, 1 - row)
                    n = (0, -1, 0)
                    right = (1, 0, 0)
                    up = (0, 0, 1)
                elif face == "L":
                    p = (-1, 1 - row, col - 1)
                    n = (-1, 0, 0)
                    right = (0, 0, 1)
                    up = (0, 1, 0)
                else:
                    p = (1 - col, 1 - row, -1)
                    n = (0, 0, -1)
                    right = (-1, 0, 0)
                    up = (0, 1, 0)

                result.append({
                    "face": face,
                    "row": row,
                    "col": col,
                    "p": p,
                    "n": n,
                    "right": right,
                    "up": up,
                })

    return result


STICKERS = build_stickers()
INDEX = {(s["p"], s["n"]): i for i, s in enumerate(STICKERS)}


def make_move_permutation(token):
    face = token[0]
    suffix = token[1:]

    normals = {
        "U": (0, 1, 0),
        "R": (1, 0, 0),
        "F": (0, 0, 1),
        "D": (0, -1, 0),
        "L": (-1, 0, 0),
        "B": (0, 0, -1),
    }

    normal = normals[face]
    q = 1 if suffix == "'" else -1
    turns = 2 if suffix == "2" else 1

    permutation = list(range(54))

    for src, sticker in enumerate(STICKERS):
        p = sticker["p"]
        n = sticker["n"]

        if dot(p, normal) == 1:
            rp, rn = p, n
            for _ in range(turns):
                rp = rotate_vector(rp, normal, q)
                rn = rotate_vector(rn, normal, q)
            dst = INDEX[(rp, rn)]
            permutation[dst] = src

    return permutation


MOVE_PERMS = {
    f + s: make_move_permutation(f + s)
    for f in FACES
    for s in ("", "'", "2")
}


def apply_move(state, token):
    permutation = MOVE_PERMS[token]
    return [state[permutation[i]] for i in range(54)]


def inverse_move(token):
    if token.endswith("'"):
        return token[0]
    if token.endswith("2"):
        return token
    return token + "'"


def point_in_polygon(point, polygon):
    x, y = point
    inside = False
    j = len(polygon) - 1

    for i in range(len(polygon)):
        xi, yi = polygon[i]
        xj, yj = polygon[j]

        if (yi > y) != (yj > y):
            cross_x = (xj - xi) * (y - yi) / (yj - yi + 0.000001) + xi
            if x < cross_x:
                inside = not inside
        j = i

    return inside


class RubikApp:
    def __init__(self):
        self.state = [face for face in FACES for _ in range(9)]

        self.yaw = -28
        self.pitch = 24
        self.zoom = 0.82

        self.selected = "U"
        self.moves = []
        self.step = 0
        self.status = "Drag to rotate the cube"

        self.polygons = []

        self.font = pygame.font.Font(None, max(22, int(H * 0.027)))
        self.small = pygame.font.Font(None, max(18, int(H * 0.021)))

        self.buttons = []
        self.fingers = {}
        self.finger_moved = set()
        self.pinch_start = None

        self.dragging = False
        self.drag_moved = False
        self.last_pos = (0, 0)

        self.build_buttons()

    def build_buttons(self):
        self.buttons = []
        margin = 10
        gap = 5
        button_height = max(42, int(H * 0.065))
        y = int(H * 0.72)

        color_width = (W - 2 * margin - 5 * gap) // 6
        for i, face in enumerate(FACES):
            rect = pygame.Rect(margin + i * (color_width + gap), y, color_width, button_height)
            self.buttons.append((rect, "color", face))

        y += button_height + 8
        actions = [
            ("SOLVE", "solve"),
            ("NEXT", "next"),
            ("BACK", "back"),
            ("RESET", "reset"),
            ("NEW", "new"),
        ]
        action_width = (W - 2 * margin - 4 * gap) // 5
        for i, (label, action) in enumerate(actions):
            rect = pygame.Rect(margin + i * (action_width + gap), y, action_width, button_height)
            self.buttons.append((rect, action, label))

    def camera(self, p):
        x, y, z = p
        a = math.radians(self.yaw)
        b = math.radians(self.pitch)

        x1 = x * math.cos(a) + z * math.sin(a)
        z1 = -x * math.sin(a) + z * math.cos(a)

        y2 = y * math.cos(b) - z1 * math.sin(b)
        z2 = y * math.sin(b) + z1 * math.cos(b)

        scale = min(W, H) * self.zoom / 3.35
        return (W / 2 + x1 * scale, H * 0.365 - y2 * scale, z2)

    def draw_cube(self):
        self.polygons = []

        s = 1.49
        core_faces = [
            ((0, 1, 0), [(-s, s, -s), (s, s, -s), (s, s, s), (-s, s, s)]),
            ((0, -1, 0), [(-s, -s, s), (s, -s, s), (s, -s, -s), (-s, -s, -s)]),
            ((1, 0, 0), [(s, s, s), (s, -s, s), (s, -s, -s), (s, s, -s)]),
            ((-1, 0, 0), [(-s, s, -s), (-s, -s, -s), (-s, -s, s), (-s, s, s)]),
            ((0, 0, 1), [(-s, s, s), (s, s, s), (s, -s, s), (-s, -s, s)]),
            ((0, 0, -1), [(s, s, -s), (-s, s, -s), (-s, -s, -s), (s, -s, -s)]),
        ]

        for normal, corners in core_faces:
            if self.camera(normal)[2] > 0.0:
                poly = [(int(self.camera(c)[0]), int(self.camera(c)[1])) for c in corners]
                pygame.draw.polygon(screen, (15, 17, 22), poly)

        items = []
        for idx, sticker in enumerate(STICKERS):
            if self.camera(sticker["n"])[2] <= 0.02:
                continue

            p = sticker["p"]
            n = sticker["n"]
            right = sticker["right"]
            up = sticker["up"]

            surface_center = tuple(p[k] + 0.5 * n[k] for k in range(3))
            depth = self.camera(surface_center)[2]

            polygon = []
            for sx, sy in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
                q = tuple(
                    surface_center[k] + 0.42 * sx * right[k] + 0.42 * sy * up[k]
                    for k in range(3)
                )
                x, y, _ = self.camera(q)
                polygon.append((int(x), int(y)))

            items.append((depth, idx, polygon))

        items.sort(key=lambda item: item[0])

        for _, idx, polygon in items:
            pygame.draw.polygon(screen, COLORS[self.state[idx]], polygon)
            self.polygons.append((idx, polygon))

    def draw_buttons(self):
        for rect, kind, value in self.buttons:
            if kind == "color":
                pygame.draw.rect(screen, COLORS[value], rect, border_radius=8)
                if value == self.selected:
                    pygame.draw.rect(screen, (255, 255, 255), rect, width=4, border_radius=8)
                label = NAMES[value]
                color = (0, 0, 0) if value in ("U", "D") else (255, 255, 255)
            else:
                pygame.draw.rect(screen, (48, 55, 70), rect, border_radius=8)
                label = value
                color = (255, 255, 255)

            text = self.small.render(label, True, color)
            screen.blit(text, text.get_rect(center=rect.center))

    def draw(self):
        screen.fill((24, 27, 35))

        title = self.font.render("RUBIK SOLVER 3D", True, (255, 255, 255))
        screen.blit(title, title.get_rect(center=(W // 2, int(H * 0.045))))

        hint = self.small.render("Drag to rotate | Pinch to zoom", True, (200, 210, 220))
        screen.blit(hint, hint.get_rect(center=(W // 2, int(H * 0.09))))

        self.draw_cube()
        self.draw_buttons()

        status = self.small.render(self.status[:90], True, (255, 225, 140))
        screen.blit(status, status.get_rect(center=(W // 2, int(H * 0.94))))

        pygame.display.flip()

    def solve(self):
        if kociemba is None:
            self.status = "Install kociemba from Pydroid Pip"
            return

        if any(self.state.count(f) != 9 for f in FACES):
            self.status = "Every color must appear 9 times"
            return

        try:
            answer = kociemba.solve("".join(self.state))
            self.moves = answer.split()
            self.step = 0
            self.status = f"Solution calculated: {len(self.moves)} moves"
        except Exception:
            self.moves = []
            self.step = 0
            self.status = "Invalid cube color arrangement"

    def next_step(self):
        if not self.moves:
            self.status = "Press SOLVE first"
            return
        if self.step >= len(self.moves):
            self.status = "Solution completed"
            return

        token = self.moves[self.step]
        self.state = apply_move(self.state, token)
        self.step += 1
        self.status = f"Move {self.step}/{len(self.moves)} : {token}"

    def previous_step(self):
        if self.step <= 0:
            self.status = "No previous move"
            return

        token = inverse_move(self.moves[self.step - 1])
        self.state = apply_move(self.state, token)
        self.step -= 1
        self.status = "Previous step"

    def restart(self):
        while self.step > 0:
            token = inverse_move(self.moves[self.step - 1])
            self.state = apply_move(self.state, token)
            self.step -= 1
        self.status = "Solution restarted"

    def reset(self):
        self.state = [face for face in FACES for _ in range(9)]
        self.moves = []
        self.step = 0
        self.status = "Cube reset"

    def handle_button(self, pos):
        for rect, kind, value in self.buttons:
            if rect.collidepoint(pos):
                if kind == "color":
                    self.selected = value
                    self.status = "Selected: " + NAMES[value]
                elif kind == "solve":
                    self.solve()
                elif kind == "next":
                    self.next_step()
                elif kind == "back":
                    self.previous_step()
                elif kind == "reset":
                    self.restart()
                elif kind == "new":
                    self.reset()
                return True
        return False

    def paint_sticker(self, pos):
        candidates = []
        px, py = pos

        for order, (idx, polygon) in enumerate(self.polygons):
            if point_in_polygon(pos, polygon):
                cx = sum(x for x, _ in polygon) / len(polygon)
                cy = sum(y for _, y in polygon) / len(polygon)
                dist2 = (cx - px) ** 2 + (cy - py) ** 2
                candidates.append((dist2, -order, idx))

        if not candidates:
            return

        candidates.sort()
        _, _, idx = candidates[0]
        sticker = STICKERS[idx]

        if sticker["row"] == 1 and sticker["col"] == 1:
            self.status = "Center stickers cannot change"
        else:
            self.state[idx] = self.selected
            self.status = "Sticker color changed"

    def run(self):
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                elif event.type == pygame.FINGERDOWN:
                    pos = (int(event.x * W), int((1 - event.y) * H))
                    self.fingers[event.finger_id] = pos
                    self.finger_moved.discard(event.finger_id)
                    if len(self.fingers) == 2:
                        pts = list(self.fingers.values())
                        self.pinch_start = (math.dist(pts[0], pts[1]), self.zoom)
                elif event.type == pygame.FINGERMOTION:
                    old = self.fingers.get(event.finger_id, (int(event.x * W), int((1 - event.y) * H)))
                    pos = (int(event.x * W), int((1 - event.y) * H))
                    self.fingers[event.finger_id] = pos

                    if len(self.fingers) >= 2 and self.pinch_start:
                        pts = list(self.fingers.values())[:2]
                        distance = math.dist(pts[0], pts[1])
                        self.zoom = max(
                            0.45,
                            min(1.35, self.pinch_start[1] * distance / max(1, self.pinch_start[0])),
                        )
                        self.finger_moved.add(event.finger_id)
                    elif len(self.fingers) == 1:
                        dx = pos[0] - old[0]
                        dy = pos[1] - old[1]
                        if abs(dx) + abs(dy) > 4:
                            self.finger_moved.add(event.finger_id)
                        self.yaw += dx * 0.55
                        self.pitch = max(-78, min(78, self.pitch + dy * 0.45))
                elif event.type == pygame.FINGERUP:
                    pos = (int(event.x * W), int((1 - event.y) * H))
                    was_drag = event.finger_id in self.finger_moved
                    if len(self.fingers) == 1 and not was_drag:
                        if not self.handle_button(pos):
                            self.paint_sticker(pos)
                    self.fingers.pop(event.finger_id, None)
                    self.finger_moved.discard(event.finger_id)
                    if len(self.fingers) < 2:
                        self.pinch_start = None
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    self.last_pos = event.pos
                    self.dragging = True
                    self.drag_moved = False
                elif event.type == pygame.MOUSEMOTION:
                    if self.dragging:
                        dx = event.pos[0] - self.last_pos[0]
                        dy = event.pos[1] - self.last_pos[1]
                        if abs(dx) + abs(dy) > 2:
                            self.drag_moved = True
                        self.yaw += dx * 0.55
                        self.pitch = max(-78, min(78, self.pitch + dy * 0.45))
                        self.last_pos = event.pos
                elif event.type == pygame.MOUSEBUTTONUP:
                    if not self.drag_moved:
                        if not self.handle_button(event.pos):
                            self.paint_sticker(event.pos)
                    self.dragging = False
                elif event.type == pygame.MOUSEWHEEL:
                    self.zoom = max(0.45, min(1.35, self.zoom + event.y * 0.06))

            self.draw()
            clock.tick(60)

        pygame.quit()
        sys.exit()


if __name__ == "__main__":
    RubikApp().run()
