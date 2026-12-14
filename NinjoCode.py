import pygame, sys, math, os, random, json

pygame.init()

# --- Tilemap constants ------------------------------------------------------
# The 3x3 block of neighbor offsets (including (0, 0), the tile itself) used
# by Tilemap.tiles_around() to grab everything near a given world position.
NEIGHBOR_OFFSET = [(-1, 0), (-1, -1), (0, -1), (1, -1), (1, 0), (0, 0), (-1, 1), (0, 1), (1, 1)]

# Tile types the player can stand on / collide with.
PHYSICS_TILES = {'grass', 'stone'}

# Tile types eligible for autotiling (picking an edge/corner variant based
# on same-type neighbors).
AUTOTILE_TYPES = {'grass', 'stone'}

# Maps a sorted tuple of "which 4-directional neighbors are the same type"
# to a variant index. This is the standard 9-variant edge/corner set (top,
# bottom, left, right, and the four corners, plus a lone/island tile falls
# through to whatever variant it already has).
#sgT 
AUTOTILE_MAP = {
    tuple(sorted([(1, 0), (0, 1)])): 0,
    tuple(sorted([(1, 0), (0, 1), (-1, 0)])): 1,
    tuple(sorted([(-1, 0), (0, 1)])): 2,
    tuple(sorted([(-1, 0), (0, 1), (0, -1)])): 3,
    tuple(sorted([(-1, 0), (0, -1)])): 4,
    tuple(sorted([(-1, 0), (0, -1), (1, 0)])): 5,
    tuple(sorted([(1, 0), (0, -1)])): 6,
    tuple(sorted([(1, 0), (0, -1), (0, 1)])): 7,
    tuple(sorted([(1, 0), (-1, 0), (0, 1), (0, -1)])): 8,
}

# Placeholder fill colors used until you load real tile sprite sheets.
TILE_COLORS = {
    'grass': (86, 176, 90),
    'stone': (120, 120, 120),
}

#sgT 
def load_images(path):
    """Load every image in a folder, in a stable (sorted) order."""
    images = []
    for file in sorted(os.listdir(path)):
        img = pygame.image.load(path + "/" + file).convert_alpha()
        images.append(img)
    return images

#sgT 
class Animation:
    """Simple frame-index based sprite animation."""

    def __init__(self, imgs, img_dur, loop=False):
        self.imgs = list(imgs)
        self.img_dur = img_dur
        self.frame = 0
        self.loop = loop

    def reset(self):
        self.frame = 0

    def img(self):
        return self.imgs[self.frame // self.img_dur]

    def update(self):
        if self.loop:
            self.frame = (self.frame + 1) % (self.img_dur * len(self.imgs))
        else:
            self.frame += 1

#sgT 
class Spark:
    """A small diamond-shaped particle used for the landing-dash effect."""

    def __init__(self, pos, angle, vel):
        self.pos = list(pos)
        self.angle = angle
        self.vel = vel
        self.color = random.randint(150, 255)

    def update(self):
        """Advance the spark. Returns True once it has run out of speed
        (i.e. it's dead and should be removed by whoever owns the list)."""
        self.pos[0] += math.cos(self.angle) * self.vel
        self.pos[1] += math.sin(self.angle) * self.vel
        self.vel = max(0, self.vel - 0.1)
        return self.vel == 0

    def render(self, surf, scroll):
        c = (self.color, self.color, self.color)
        points = [
            (self.pos[0] + math.cos(self.angle) * self.vel * 3 - scroll[0],
             self.pos[1] + math.sin(self.angle) * self.vel * 3 - scroll[1]),
            (self.pos[0] + math.cos(self.angle + math.pi * 0.5) * self.vel * 0.5 - scroll[0],
             self.pos[1] + math.sin(self.angle + math.pi * 0.5) * self.vel * 0.5 - scroll[1]),
            (self.pos[0] + math.cos(self.angle + math.pi) * self.vel * 3 - scroll[0],
             self.pos[1] + math.sin(self.angle + math.pi) * self.vel * 3 - scroll[1]),
            (self.pos[0] + math.cos(self.angle - math.pi * 0.5) * self.vel * 0.5 - scroll[0],
             self.pos[1] + math.sin(self.angle - math.pi * 0.5) * self.vel * 0.5 - scroll[1]),
        ]
        pygame.draw.polygon(surf, c, points)
#sgT 
class Weapon:
    """A thrown knife. Renamed from 'Wepon' -> 'Weapon' (typo fix)."""

    LIFETIME = 600  # frames before it despawns

    def __init__(self, image, vel, pos, angle):
        self.vel = list(vel)
        self.pos = list(pos)
        self.rect = pygame.Rect(self.pos[0], self.pos[1], 19, 19)
        self.angle = math.degrees(angle) + 45
        self.tip = pygame.math.Vector2(12, 0).rotate_rad(angle)
        self.image = pygame.transform.rotate(image, -self.angle)
        self.timer = 0
        

    def is_expired(self):
        return self.timer >= self.LIFETIME

    def update(self, tilemap):
        self.stuck = False
        tip = (self.pos[0] + 9.5 + self.tip.x, self.pos[1] + 9.5 + self.tip.y)
        # Weapon.update
        self.timer += 1
        if self.stuck:
            return
        for _ in range(100):
            self.pos[0] += self.vel[0] / 100
            self.pos[1] += self.vel[1] / 100
            if tilemap.solid_check((tip[0], tip[1])):
                self.stuck = True
                self.vel = [0, 0]
                break

    def render(self, surf, scroll):
        
        img = pygame.transform.scale(self.image, (19, 19))
        surf.blit(img, (self.pos[0] - scroll[0], self.pos[1] - scroll[1]))
        pygame.draw.rect(surf, (255, 0, 0), (self.pos[0] + 9 - scroll[0], self.pos[1] + 9 - scroll[1], self.tip.x, self.tip.y), 1)
#sgT 
def collide_with_tilemap(rect, dx, dy, tilemap):
    """Moves rect by (dx, dy), resolving against tilemap's solid tiles.
    Returns which sides got hit this call, so callers (abilities, mainly)
    can react to "I just hit something" instead of guessing."""
    collisions = {'top': False, 'bottom': False, 'left': False, 'right': False}

    rect.x += dx
    for tile_rect in tilemap.physics_rects_around(rect.center):
        if rect.colliderect(tile_rect):
            if dx > 0:
                rect.right = tile_rect.left
                collisions['right'] = True
            elif dx < 0:
                rect.left = tile_rect.right
                collisions['left'] = True

    rect.y += dy
    for tile_rect in tilemap.physics_rects_around(rect.center):
        if rect.colliderect(tile_rect):
            if dy > 0:
                rect.bottom = tile_rect.top
                collisions['bottom'] = True
            elif dy < 0:
                rect.top = tile_rect.bottom
                collisions['top'] = True

    return collisions


class Player:
    """The controllable ninja: movement, gravity, jump, dash and pound."""

    
    GROUND_Y = 350
        #sgT 
    def __init__(self, Game, pos, size, sparks):
        self.pos = list(pos)
        self.inv = {}
        self.size = size
        self.rect = pygame.Rect(self.pos[0], self.pos[1], self.size[0], self.size[1])
        self.vel = [0, 0]
        self.dash_vel = [0, 0]   # was "Dvel"
        self.jump = 1
        self.dash = 2
        self.on_ground = True
        self.sparks = sparks # shared list owned by Game, so we can spawn into it
        self.rotation = 0  # for the pound effect, rotates the player sprite while dashing
        self.Wvect1 = pygame.math.Vector2(-13, 2)
        self.Wvect2 = pygame.math.Vector2(13, 2)
        self.game = Game
        self.handB = pygame.math.Vector2(-13, 2)  # default hand position for weapon icon
        self.air_time = 0  # frames since last on_ground
        self.wepNum = {'knife': 99}  # example weapon inventory
        

    # --- input-facing helpers -------------------------------------------------
    def move_left(self):
        if self.rotation == 90:
            self.vel[1] = 4
        if self.rotation == -90:
            self.vel[1] = -4
        if self.rotation == 0:
            self.vel[0] = -4
        if self.rotation == 180:
            self.vel[0] = -4

    def move_right(self):
        if self.rotation == 90:
            self.vel[1] = -4
        if self.rotation == -90:
            self.vel[1] = 4
        if self.rotation == 0:
            self.vel[0] = 4
        if self.rotation == 180:
            self.vel[0] = 4
    def stop_x(self):
        if self.rotation == 0 or self.rotation == 180:
            self.vel[0] = 0
        elif self.rotation == 90 or self.rotation == -90:
            self.vel[1] = 0

    def try_jump(self):
        if self.jump:
            if self.rotation == 0:
                self.vel[1] = -8.5
            elif self.rotation == 180:
                self.vel[1] = 8.5
            elif self.rotation == 90:
                self.vel[0] = -8.5
            elif self.rotation == -90:
                self.vel[0] = 8.5
            self.jump -= 1
    def ground_reset(self):
        self.jump = 1
        self.dash = 2
        self.air_time = 0
        self.on_ground = True
    def try_dash(self, flip):
        """Returns True if a dash was actually triggered."""
        if not self.dash:
            return False
        self.dash -= 1
        
        
        
        if self.rotation == 0:
            self.dash_vel[0] = -13 if flip else 13
            self.vel[1] = -3
        if self.rotation == 180:
            self.dash_vel[0] = 13 if flip else -13
            self.vel[1] = 3
        if self.rotation == 90:
            self.dash_vel[1] = 13 if flip else -13
            self.vel[0] = -3
        if self.rotation == -90:
            self.dash_vel[1] = -13 if flip else 13
            self.vel[0] = 3
        return True

    def pound(self, target_pos, tilemap):
        mx, my = target_pos
        angle = math.atan2(my - self.rect.y, mx - self.rect.x)
        self.dash_vel = [math.cos(angle) * 5, math.sin(angle) * 5]
        for _ in range(200):
            collisions = self.update(tilemap, dashing=True)
            if any(collisions.values()):
                break  # hit something solid — done, stop simulating further steps

    # --- per-frame physics ------------------------------------------------
    def update(self, tilemap, dashing=False):
        
        
        if self.rotation == 0:
            self.GRAVITY = [0, 0.55]
        if self.rotation == 180:
            self.GRAVITY = [0, -0.55]
        if self.rotation == 90:
            self.GRAVITY = [0.55, 0]
        if self.rotation == -90:
            self.GRAVITY = [-0.55, 0]
        if dashing:
            frame_movement = [self.dash_vel[0], self.dash_vel[1]]
        else:
            for i in (0, 1):
                if self.dash_vel[i] > 0:
                    self.dash_vel[i] = max(0, self.dash_vel[i] - 0.6)
                elif self.dash_vel[i] < 0:
                    self.dash_vel[i] = min(0, self.dash_vel[i] + 0.6)
            frame_movement = [self.vel[0] + self.dash_vel[0], self.vel[1] + self.dash_vel[1]]

        collisions = collide_with_tilemap(self.rect, frame_movement[0], frame_movement[1], tilemap)
        
        if collisions['left'] or collisions['right'] or collisions['top'] or collisions['bottom']:
            if dashing:
                self.dash_vel = [0, 0]  # bonked into a wall while dashing
                for i in range(100):
                    spark_angle = random.random() * math.pi * 2
                    self.sparks.append(Spark(self.rect.center, spark_angle, 2 + random.random()))
            
                if collisions['left']:
                    
                    
                    self.rotation = -90
                    self.rect.size = (self.size[1], self.size[0])
                    self.vel[1] = 0
                    
                elif collisions['right']:
                    
                    self.rect.size = (self.size[1], self.size[0])
                    self.vel[1] = 0
                    self.rotation = 90
                elif collisions['top']:
                    self.rect.size = (self.size[0], self.size[1])
                    self.rotation = 180
                    
                    self.vel[0] = 0
                if collisions['bottom']:
                    
                    self.rect.size = (self.size[0], self.size[1])
                    self.rotation = 0
                    self.vel[0] = 0
                


            if collisions['left'] and self.rotation == -90:
                self.vel[0] = 0
                self.handB = self.Wvect1.rotate(90) if self.game.flip else self.Wvect2.rotate(90)
                
                self.ground_reset()
                
            elif collisions['right'] and self.rotation == 90:
                self.vel[0] = 0
                self.handB = self.Wvect1.rotate(-90) if self.game.flip else self.Wvect2.rotate(-90)
                self.ground_reset()
                
            elif collisions['top'] and self.rotation == 180:
                self.vel[1] = 0
                self.ground_reset()
                self.handB = self.Wvect1.rotate(180) if self.game.flip else self.Wvect2.rotate(180)
            if collisions['bottom'] and self.rotation == 0:
                self.vel[1] = 0
                self.ground_reset()
                self.handB = self.Wvect1 if self.game.flip else self.Wvect2
                
        
                
            
        else:
            self.air_time += 1
            if self.air_time > 6:
                
                self.on_ground = False

        if collisions['top'] and self.vel[1] < 0:
            self.vel[1] = 0  # bonked head on a tile above

        if not dashing:
            self.vel[1] += self.GRAVITY[1]
            self.vel[0] += self.GRAVITY[0]
        self.attrS = {"left": self.rect.midleft, "right": self.rect.midright, "top": self.rect.midtop, "bottom": self.rect.midbottom}
        self.pos[0] = self.rect.x
        self.pos[1] = self.rect.y
        return collisions
#sgT 
class Tilemap:
    """Grid-based tilemap using your dictionary-with-string-keys strategy:

        self.tilemap['3;10'] = {'type': 'grass', 'variant': 1, 'pos': (3, 10)}

    Storing tiles in a dict keyed by 'x;y' (instead of a 2D array) means the
    map can be sparse and effectively infinite in any direction - you only
    pay for tiles that actually exist, and lookups are O(1) by key.

    
    """

    def __init__(self, game, tile_size=16):
        self.game = game
        self.tile_size = tile_size
        self.tilemap = {}        # on-grid tiles, keyed by 'x;y'
        self.offgrid_tiles = []  # decorations etc. that don't snap to the grid

    # ------------------------------------------------------------ editing
    def tile_key(self, tile_pos):
        """(grid_x, grid_y) -> 'x;y' key string."""
        return str(tile_pos[0]) + ';' + str(tile_pos[1])

    def set_tile(self, tile_pos, tile_type, variant=0):
        key = self.tile_key(tile_pos)
        self.tilemap[key] = {'type': tile_type, 'variant': variant, 'pos': tile_pos}

    def remove_tile(self, tile_pos):
        self.tilemap.pop(self.tile_key(tile_pos), None)

    def pos_to_tile(self, pos):
        """World pixel pos -> (grid_x, grid_y)."""
        return int(pos[0] // self.tile_size), int(pos[1] // self.tile_size)

    # ------------------------------------------------------------ queries
    def solid_check(self, pos):
        tile_loc = str(int(pos[0] // self.tile_size)) + ';' + str(int(pos[1] // self.tile_size))
        if tile_loc in self.tilemap:
            if self.tilemap[tile_loc]['type'] in PHYSICS_TILES:
                return self.tilemap[tile_loc]
        return None

    def tiles_around(self, pos):
        tiles = []
        tile_loc = (int(pos[0] // self.tile_size), int(pos[1] // self.tile_size))
        for offset in NEIGHBOR_OFFSET:
            check_loc = str(tile_loc[0] + offset[0]) + ';' + str(tile_loc[1] + offset[1])
            if check_loc in self.tilemap:
                tiles.append(self.tilemap[check_loc])
        return tiles

    def physics_rects_around(self, pos):
        """Solid-tile rects near `pos` - for an entity to collide against.
        Not called by Player yet per your note; ready for when we hook up
        tilemap collision."""
        rects = []
        for tile in self.tiles_around(pos):
            if tile['type'] in PHYSICS_TILES:
                rects.append(pygame.Rect(
                    tile['pos'][0] * self.tile_size,
                    tile['pos'][1] * self.tile_size,
                    self.tile_size, self.tile_size,
                ))
        return rects

    # ------------------------------------------------------------ autotiling
    def autotile(self):
        """Pick an edge/corner variant for each tile based on which of its
        4-directional neighbors are the same type. Call this after editing
        the map (e.g. after loading, or after placing/removing tiles)."""
        for loc in self.tilemap:
            tile = self.tilemap[loc]
            neighbors = set()
            for shift in [(1, 0), (-1, 0), (0, -1), (0, 1)]:
                check_loc = str(tile['pos'][0] + shift[0]) + ';' + str(tile['pos'][1] + shift[1])
                if check_loc in self.tilemap:
                    if self.tilemap[check_loc]['type'] == tile['type']:
                        neighbors.add(shift)
            neighbors = tuple(sorted(neighbors))
            if (tile['type'] in AUTOTILE_TYPES) and (neighbors in AUTOTILE_MAP):
                tile['variant'] = AUTOTILE_MAP[neighbors]

    # ------------------------------------------------------------ persistence
    def save(self, path):
        with open(path, 'w') as f:
            json.dump({
                'tilemap': self.tilemap,
                'tile_size': self.tile_size,
                'offgrid': self.offgrid_tiles,
            }, f)

    def load(self, path):
        with open(path, 'r') as f:
            data = json.load(f)
        # JSON can't store tuples, so tile['pos'] comes back as a list -
        # convert it back to a tuple so it keeps behaving like the rest of
        # this class (and physics_rects_around/autotile) expect.
        self.tilemap = {}
        for key, tile in data['tilemap'].items():
            tile['pos'] = tuple(tile['pos'])
            self.tilemap[key] = tile
        self.tile_size = data['tile_size']
        self.offgrid_tiles = data['offgrid']

    # ------------------------------------------------------------ rendering
    def render(self, surf, offset=(0, 0)):
        for tile in self.offgrid_tiles:
            img = self.game.tile_image(tile['type'], tile['variant'])
            surf.blit(img, (tile['pos'][0] - offset[0], tile['pos'][1] - offset[1]))

        # Only sweep the region roughly on-screen instead of the whole dict,
        # so a big/sparse map doesn't tank performance every frame.
        x0 = int(offset[0] // self.tile_size)
        x1 = int((offset[0] + surf.get_width()) // self.tile_size) + 1
        y0 = int(offset[1] // self.tile_size)
        y1 = int((offset[1] + surf.get_height()) // self.tile_size) + 1

        for x in range(x0, x1):
            for y in range(y0, y1):
                tile = self.tilemap.get(str(x) + ';' + str(y))
                if tile:
                    img = self.game.tile_image(tile['type'], tile['variant'])
                    surf.blit(img, (tile['pos'][0] * self.tile_size - offset[0],
                                     tile['pos'][1] * self.tile_size - offset[1]))
import pygame

class Text:
    def __init__(self):
        self.fonts = {}   # remembers fonts by (size, bold) so each is only made once

    def get_font(self, size, bold):
        if (size, bold) not in self.fonts:
            font = pygame.font.Font(None, size)   # None = pygame's default font
            font.set_bold(bold)
            self.fonts[(size, bold)] = font
        return self.fonts[(size, bold)]

    def draw(self, surf, text, pos, color=(255, 255, 255), size=24, bold=False, anchor="topleft"):
        img = self.get_font(size, bold).render(text, True, color)
        rect = img.get_rect(**{anchor: pos})
        surf.blit(img, rect)
class Cooldown:
    """Simple cooldown timer for abilities like dashing or throwing weapons."""

    def __init__(self):
        self.cooldowns = {}

    def update(self, name, duration=0):
        if name in self.cooldowns:
            self.cooldowns[name] = max(0, self.cooldowns.get(name, 0) - 1)
            if self.cooldowns[name] == 0:
                return True  # cooldown is ready
            return False
        else:
            self.cooldowns[name] = duration
            return True  # no cooldown yet, so it's ready
    
#sgT 
class Game:
    """Owns the window, asset dict, entities, and the main loop."""

    def __init__(self):
        self.text = Text()
        self.COD = Cooldown()
        self.inv = False
        self.screen = pygame.display.set_mode((800, 600), pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.Wpos = (0, 0)  # weapon icon position on screen
        self.assets = {
            "run": load_images("ninjoRun"),
            "idle": pygame.image.load("ninjo.png").convert_alpha(),
            "inv": pygame.image.load("gui/inventory.png"),
        }
        self.weapon_img = pygame.image.load("objects/Knife.png").convert_alpha()
        # put this once near the top of the file, outside any function
        self.SPRITE_NUDGE = {
        0:   (0, 2),    # bottom (on the floor)
        90:  (1, 0),    # right wall
        -90: (6, 0),    # left wall
        180: (0, 6),    # top (on the ceiling)
}
        self.sparks = []
        self.weapons = []

        self._tile_image_cache = {}
        self.tilemap = Tilemap(self, tile_size=16)
        self._build_test_level()  # TEMPORARY - replace with Tilemap.load(...) once you have a real map

        self.player = Player(self, (400, 300), (15, 20), self.sparks)
        self.run_anim = Animation(self.assets["run"], 7, loop=True)

        self.scroll = [0, 0]
        self.flip = False
        self.move = [False, False]
        self.wcool = 0          # weapon-throw cooldown
        self.dash_cooldown = 0  # was "DT"
        self.wvel = [0, 0]      # decaying throw-direction vector (for feel/vfx)
        self.mouse_pos = (0, 0)
        self.debug_hitbox = True  # flip to True to draw the player's collision box

        self.display = None  # low-res render target, created each frame
    #sgT 
    def _build_test_level(self):
        """Placeholder level so the tilemap is visible right away. Swap this
        out for self.tilemap.load('map.json') (built with a real editor, or
        by hand) whenever you're ready - nothing else needs to change."""
        for x in range(-5, 30):
            self.tilemap.set_tile((x, 22), 'stone')
        for x in range(-5, 30):
                    self.tilemap.set_tile((x, 0), 'stone')
        for x in range(6, 11):
            self.tilemap.set_tile((x, 19), 'stone')
        for y in range(0, 23):
                    self.tilemap.set_tile((-6, y), 'stone')
        for y in range(0, 23):
            self.tilemap.set_tile((29, y), 'stone')
        self.tilemap.autotile()

    def tile_image(self, tile_type, variant):
        """Look up (and lazily build) the Surface for a tile type/variant.

        There's no real tile art loaded yet, so this generates a flat-color
        placeholder square per type and ignores `variant` for the color -
        the variant index is still computed by Tilemap.autotile() and stored
        per-tile, so swapping this out for real sprite sheets later (e.g.
        self.assets['tiles'][tile_type][variant]) is a one-line change here.
        """
        key = (tile_type, variant)
        if key not in self._tile_image_cache:
            surf = pygame.Surface((self.tilemap.tile_size, self.tilemap.tile_size))
            surf.fill(TILE_COLORS.get(tile_type, (255, 0, 255)))
            self._tile_image_cache[key] = surf
        return self._tile_image_cache[key]

    # ------------------------------------------------------------------ loop
    #sgT 
    def run(self):
        while True:
            
            self.begin_frame()
            if not self.inv:
                
                self.handle_events()
            else:
                pass
            self.render()
            self.update()   
            self.clock.tick(60)
    def inventory(self):
    
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_e:
                    self.inv = False
        

    def begin_frame(self):
        self.display = pygame.surface.Surface(
            (self.screen.get_width() // 2, self.screen.get_height() // 2), pygame.SRCALPHA
        )
        self.display.fill((0, 0, 0))
    #sgT 
    def update(self):
        if self.inv:
            self.inventory()
        self.wcool = max(0, self.wcool - 1)
        self.dash_cooldown = max(0, self.dash_cooldown - 1)

        # BUG FIX: filter with a list-comprehension copy instead of
        # mutating `self.weapons` while iterating over it directly.
        self.weapons[:] = [w for w in self.weapons if not w.is_expired()]
        
        mx, my = pygame.mouse.get_pos()
        mx *= self.display.get_width() / self.screen.get_width()
        my *= self.display.get_height() / self.screen.get_height()
        self.mouse_pos = (mx + self.scroll[0], my + self.scroll[1])
        #(self.player.rect.centerx - self.display.get_width() / 2 - self.scroll[0]) / 8
        #(self.player.rect.centery - self.display.get_height() / 2 - self.scroll[1]) / 8
        self.scroll[0] = -150
        self.scroll[1] = - 8

        self.sparks[:] = [s for s in self.sparks if not s.update()]

        for i in (0, 1):
            if self.wvel[i] > 0:
                self.wvel[i] = max(0, self.wvel[i] - 0.2)
            elif self.wvel[i] < 0:
                self.wvel[i] = min(0, self.wvel[i] + 0.2)

        self.player.update(self.tilemap)

        if (self.move[0] or self.move[1]) and self.player.on_ground:
            self.run_anim.update()
        else:
            self.run_anim.reset()

        for wep in self.weapons:
            wep.update(self.tilemap)

    # ---------------------------------------------------------------- render
    #sgT 
    def render(self):
        d = self.display
        p = self.player
        for wep in self.weapons:
                    wep.render(d, self.scroll)
            
        if not self.debug_hitbox:
            pygame.draw.rect(d, (255, 0, 0), p.rect.move(-self.scroll[0], -self.scroll[1]))

        

        self.tilemap.render(d, offset=self.scroll)
        
        for spark in self.sparks:
            spark.render(d, self.scroll)

        if (self.move[0] or self.move[1]) and p.on_ground:
            sprite = self.run_anim.img()
        else:
            sprite = self.assets["idle"]
        # in render(), replace your Ppos line with these two
        ox, oy = self.SPRITE_NUDGE[p.rotation]
        Ppos = (p.rect.x - p.rect.width // 2 + ox - self.scroll[0],
        p.rect.y - p.rect.height // 2 + oy - self.scroll[1])
        d.blit(pygame.transform.rotate(pygame.transform.flip(sprite, self.flip, False), self.player.rotation),
               (Ppos))
        
        if not self.wcool and not self.player.wepNum['knife'] <= 0:
            if self.flip:
                icon = pygame.transform.rotate(self.weapon_img, 180 + self.player.rotation)
                self.Wpos = (p.rect.x + self.player.handB.x - self.scroll[0], p.rect.y + self.player.handB.y - self.scroll[1])
            else:
                icon = pygame.transform.rotate(self.weapon_img, -90 + self.player.rotation)
                self.Wpos = (p.rect.x + self.player.handB.x - self.scroll[0], p.rect.y + self.player.handB.y - self.scroll[1])
            d.blit(pygame.transform.scale(icon, (18, 18)), self.Wpos)

        
        if self.inv:
            d.blit(pygame.transform.scale(self.assets["inv"], (500, 350)), (140, 20))
            if self.player.wepNum['knife']:
                d.blit(pygame.transform.scale(self.weapon_img, (55, 55)), (408, 309))
                self.text.draw(d, str(self.player.wepNum['knife']), (450, 335), size=24, bold=True, color=(255, 255, 255))
                
        self.screen.blit(pygame.transform.scale(d, (self.screen.get_width(), self.screen.get_height())), (0, 0))
        pygame.display.update()

    # ---------------------------------------------------------------- events
    #sgT 
    def handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

            if e.type == pygame.VIDEORESIZE:
                self.screen = pygame.display.set_mode((e.w, e.h), pygame.RESIZABLE)

            elif e.type == pygame.MOUSEBUTTONDOWN:
                if e.button == 1:
                    self.throw_weapon()
                elif e.button == 3:
                    self.player.pound(self.mouse_pos, self.tilemap)

            elif e.type == pygame.KEYDOWN:
                self.on_key_down(e.key)

            elif e.type == pygame.KEYUP:
                self.on_key_up(e.key)

    def on_key_down(self, key):
        if key == pygame.K_e:
            self.inv = not self.inv
        if key == pygame.K_d:
            self.player.move_right()
            self.flip = True if self.player.rotation == 180 else False
            self.move[1] = True
        elif key == pygame.K_a:
            self.player.move_left()
            self.flip = False if self.player.rotation == 180 else True
            self.move[0] = True
        elif key == pygame.K_w or key == pygame.K_SPACE:
            self.player.try_jump()
        elif key == pygame.K_s:
            if not self.dash_cooldown:
                if self.player.try_dash(self.flip):
                    self.dash_cooldown = 1

    def on_key_up(self, key):
        if key == pygame.K_d:
            if self.move[1] and not self.move[0]:
                self.player.stop_x()
            self.move[1] = False
        if key == pygame.K_a:
            if self.move[0] and not self.move[1]:
                self.player.stop_x()
            self.move[0] = False
    #sgT 
    def throw_weapon(self):
        if self.wcool or self.player.wepNum['knife'] <= 0:
            return
        mx, my = self.mouse_pos
        self.player.wepNum['knife'] -= 1
        angle = math.atan2(my - self.player.rect.centery, mx - self.player.rect.centerx)
        self.wvel = [math.cos(angle) * 15, math.sin(angle) * 15]
        if self.player.rotation == 0:
            if self.wvel[0] > 5:
                self.flip = False
            if self.wvel[0] < -5:
                self.flip = True
        if self.player.rotation == 180:
            if self.wvel[0] > 5:
                self.flip = True
            if self.wvel[0] < -5:
                self.flip = False
        if self.player.rotation == 90:
            if self.wvel[1] > 5:
                self.flip = True
            if self.wvel[1] < -5:
                self.flip = False
        if self.player.rotation == -90:
            if self.wvel[1] > 5:
                self.flip = False
            if self.wvel[1] < -5:
                self.flip = True
        

        # BUG FIX: store spawn position in world-space (same convention as
        # Player.rect and Spark.pos). Previously this subtracted `scroll`
        # here AND Weapon.rednder() subtracted it again, so the weapon spawned
        # offset from the player by roughly double the current scroll amount
        # instead of right at the player's hand.
        spawn = [
            self.Wpos[0] + self.scroll[0] - 5,  # center of the weapon icon
            self.Wpos[1] + self.scroll[1]
        ]
        self.weapons.append(Weapon(self.weapon_img, self.wvel, spawn, angle))
        self.wcool = 3


if __name__ == "__main__":
    Game().run()

    huhhhhhhhhhhh