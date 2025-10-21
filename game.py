import pygame
import random
import sys
import os
from enum import Enum, auto
from dataclasses import dataclass

# =======================
# Config & Constantes
# =======================
WIDTH, HEIGHT = 800, 600
FPS = 60
ROOM_PADDING = 60
FONT_NAME = "arial"

# Physique / Plateformer
GROUND_OFFSET = 120      # hauteur du sol (plus c'est grand, plus le sol est haut)
GRAVITY = 2000           # px/s^2
JUMP_FORCE = 700         # vitesse initiale du saut
MOVE_SPEED = 240         # vitesse horizontale

# Dossier des assets (pour l'instant, on gère uniquement player.png)
ASSET_PATH = "assets"    # placez un player.png ici (optionnel)
PLAYER_SPRITE_HEIGHT = 72  # hauteur cible du sprite du joueur

# Probabilités de salle (hors contraintes boss)
ROOM_WEIGHTS = {
    "ENEMY": 0.5,
    "BOSS": 0.15,
    "HEAL": 0.2,
    "ITEM": 0.15,
}

# Couleurs
WHITE = (240, 240, 240)
BLACK = (10, 10, 10)
RED = (200, 60, 60)
GREEN = (60, 170, 80)
BLUE = (70, 120, 200)
ORANGE = (220, 140, 60)
YELLOW = (225, 200, 60)
GREY = (60, 60, 60)
MID = (30, 30, 30)

# =======================
# Utilitaires
# =======================
def load_image(filename, target_h=None):
    try:
        path = os.path.join(ASSET_PATH, filename)
        if not os.path.exists(path):
            return None
        img = pygame.image.load(path).convert_alpha()
        if target_h is not None and img.get_height() != target_h:
            ratio = target_h / img.get_height()
            img = pygame.transform.smoothscale(img, (int(img.get_width() * ratio), target_h))
        return img
    except Exception:
        return None

# =======================
# Modèles
# =======================
class RoomType(Enum):
    STARTER = auto()   # salle de départ, vide avec message
    ENEMY = auto()
    BOSS = auto()
    HEAL = auto()
    ITEM = auto()      # salle bonus: choix d'items

@dataclass
class Item:
    name: str
    description: str
    color: tuple

    def apply(self, player):
        pass

class Player:
    def __init__(self):
        # Stats
        self.max_hp = 100
        self.hp = self.max_hp
        self.attack = 12

        # Physique
        self.size = 26   # taille utilisée pour collisions si pas de sprite
        self.pos = pygame.Vector2(WIDTH // 2, HEIGHT // 2)
        self.vel = pygame.Vector2(0, 0)

        # Compteurs
        self.kills = 0
        self.boss_kills = 0

        # Effets/Stats avancées
        self.crit_chance = 0.05  # 5%
        self.lifesteal = 0.0     # % des dégâts rendus en PV
        self.block_chance = 0.0  # annule complètement un coup
        self.thorns = 0          # dégâts renvoyés au contact
        self.regen_on_clear = 0  # PV rendus à la fin d'une salle

        # Inventaire
        self.inventory: list[Item] = []

    def on_ground(self, ground_y: int) -> bool:
        return self.pos.y >= ground_y - 0.1

    def snap_to_ground(self, ground_y: int):
        self.pos.y = ground_y - 0.1
        self.vel.y = 0

    def heal_percent(self, pct: float) -> int:
        amount = max(1, int(self.max_hp * pct))
        self.hp = min(self.max_hp, self.hp + amount)
        return amount

    def take_damage(self, dmg: int):
        self.hp = max(0, self.hp - dmg)

    def add_item(self, item: Item):
        self.inventory.append(item)

class Enemy:
    def __init__(self, is_boss=False):
        self.is_boss = is_boss
        self.name = ""
        if is_boss:
            self.tier = "Boss"
            self.name = random.choice(["Minotaure", "Dragonnet", "Seigneur d'acier"])
            self.max_hp = random.randint(100, 140)
            self.attack = random.randint(13, 19)
            self.color = ORANGE
            self.size = 34
        else:
            # Trois variantes: Faible (-20%), Normal, Fort (+20%)
            self.tier = random.choice(["Faible", "Normal", "Fort"])
            base_hp = random.randint(35, 60)
            base_atk = random.randint(6, 10)
            if self.tier == "Faible":
                self.name = random.choice(["Kobold", "Rongeur géant", "Larbin"])
                self.max_hp = max(1, int(base_hp * 0.8))
                self.attack = max(1, int(base_atk * 0.8))
                self.color = (180, 120, 120)
                self.size = 22
            elif self.tier == "Fort":
                self.name = random.choice(["Brute", "Champion", "Chevalier noir"])
                self.max_hp = int(base_hp * 1.2)
                self.attack = int(base_atk * 1.2)
                self.color = (210, 70, 70)
                self.size = 26
            else:
                self.name = random.choice(["Bandit", "Squelette", "Goule"])
                self.max_hp = base_hp
                self.attack = base_atk
                self.color = RED
                self.size = 24

        self.hp = self.max_hp
        self.pos = pygame.Vector2(WIDTH // 2 + 160, HEIGHT // 2)  # x ajusté dans Game.update

class Room:
    def __init__(self, rtype: RoomType, item_options: list[Item] | None = None):
        self.type = rtype
        self.enemy: Enemy | None = None
        self.item_options: list[Item] = item_options or []
        if rtype in (RoomType.ENEMY, RoomType.BOSS):
            self.enemy = Enemy(is_boss=(rtype == RoomType.BOSS))
        self.cleared = False
        self.message = self._make_message()

    def _make_message(self):
        if self.type == RoomType.STARTER:
            return "Bienvenue aventurier ! Avancez vers la PORTE pour commencer."
        if self.type == RoomType.ENEMY:
            return "Une créature surgit !"
        if self.type == RoomType.BOSS:
            return "Un BOSS imposant bloque le passage !"
        if self.type == RoomType.HEAL:
            return "Sanctuaire de soin : +15% PV si vous l'activez (E)."
        if self.type == RoomType.ITEM:
            return "Salle bonus : choisissez 1 objet (touche 1 ou 2)."
        return ""

class GameState(Enum):
    EXPLORING = auto()
    FIGHTING = auto()
    RESOLVED = auto()
    GAME_OVER = auto()

# =======================
# Items
# =======================
def build_item_pool() -> list[Item]:
    pool: list[Item] = []

    class Blade(Item):
        def apply(self, p): p.attack += 4
    pool.append(Blade("Lame affûtée", "+4 ATK (dégâts plus stables)", (160, 90, 200)))

    class Berserk(Item):
        def apply(self, p): p.crit_chance += 0.15
    pool.append(Berserk("Charme berserk", "+15% chance de critique (x2)", (220, 140, 60)))

    class Vamp(Item):
        def apply(self, p): p.lifesteal += 0.15
    pool.append(Vamp("Anneau vampirique", "Vol de vie: 15%", (80, 200, 200)))

    class Aegis(Item):
        def apply(self, p): p.block_chance += 0.20
    pool.append(Aegis("Égide légère", "20% de bloquer complètement un coup", (70, 120, 200)))

    class Thorns(Item):
        def apply(self, p): p.thorns += 3
    pool.append(Thorns("Cape d'épines", "Renvoie 3 dégâts lorsqu'on vous touche", (60, 170, 80)))

    class Vital(Item):
        def apply(self, p):
            p.max_hp += 20
            p.hp = min(p.max_hp, p.hp + 20)
    pool.append(Vital("Cœur de vitalité", "+20 PV max & soigne 20 PV", (225, 200, 60)))

    class Boots(Item):
        def apply(self, p): pass  # vitesse horizontale globale — on pourrait l'augmenter si on veut
    pool.append(Boots("Bottes d'explorateur", "Confort (placeholder, effet cosmétique)", (240, 240, 240)))

    class Rest(Item):
        def apply(self, p): p.regen_on_clear += 6
    pool.append(Rest("Pierre de repos", "+6 PV à la fin de chaque salle", (200, 200, 200)))

    return pool

ITEM_POOL = build_item_pool()

# =======================
# Jeu
# =======================
class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Mini Roguelike 2D – Plateformer + Items")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont(FONT_NAME, 20)
        self.bigfont = pygame.font.SysFont(FONT_NAME, 34, bold=True)

        # Monde
        self.ground_y = HEIGHT - ROOM_PADDING - GROUND_OFFSET

        # Joueur & sprite
        self.player = Player()
        self.spr_player = load_image("player.png", target_h=PLAYER_SPRITE_HEIGHT)

        # État
        self.state = GameState.EXPLORING
        self.rooms_cleared = 0           # ne compte pas la salle STARTER
        self.force_boss_next = False     # pour HEAL -> BOSS
        self.current_room = Room(RoomType.STARTER)
        self.turn_log: list[str] = []
        self.auto_fight = False

        # Porte (au sol, côté droit)
        door_w, door_h = 80, 80
        door_x = WIDTH - ROOM_PADDING - 10 - door_w
        door_y = int(self.ground_y - door_h)
        self.door_rect = pygame.Rect(door_x, door_y, door_w, door_h)

        # Démarrage : placer le joueur au sol côté gauche
        self.player.pos.update(ROOM_PADDING + 120, self.ground_y - 0.1)

    # ---------- Génération de salles ----------
    def pick_two_items(self):
        owned = {i.name for i in self.player.inventory}
        available = [it for it in ITEM_POOL if it.name not in owned]
        pool = available if len(available) >= 2 else ITEM_POOL
        choice = random.sample(pool, 2)
        def clone(it):
            return it.__class__(it.name, it.description, it.color)
        return [clone(choice[0]), clone(choice[1])]

    def weighted_room_type(self) -> RoomType:
        names, weights = zip(*ROOM_WEIGHTS.items())
        pick = random.choices(names, weights=weights, k=1)[0]
        return {
            "ENEMY": RoomType.ENEMY,
            "BOSS": RoomType.BOSS,
            "HEAL": RoomType.HEAL,
            "ITEM": RoomType.ITEM,
        }[pick]

    def weighted_room_type_no_boss(self) -> RoomType:
        no_boss = dict(ROOM_WEIGHTS)
        extra = no_boss.pop("BOSS")
        share = extra / 3.0
        for k in ("ENEMY", "HEAL", "ITEM"):
            no_boss[k] += share
        names, weights = zip(*no_boss.items())
        pick = random.choices(names, weights=weights, k=1)[0]
        return {"ENEMY": RoomType.ENEMY, "HEAL": RoomType.HEAL, "ITEM": RoomType.ITEM}[pick]

    def generate_room(self) -> Room:
        # contrainte HEAL -> BOSS si déjà imposé et au moins 8 salles faites
        if self.force_boss_next and self.rooms_cleared >= 8:
            self.force_boss_next = False
            return Room(RoomType.BOSS)

        rtype = self.weighted_room_type()

        # pas de boss avant 8 salles
        if rtype == RoomType.BOSS and self.rooms_cleared < 8:
            rtype = self.weighted_room_type_no_boss()

        # si boss tiré et conditions ok, insérer une salle de soin et forcer boss ensuite
        if rtype == RoomType.BOSS:
            self.force_boss_next = True
            return Room(RoomType.HEAL)

        if rtype == RoomType.ITEM:
            return Room(RoomType.ITEM, item_options=self.pick_two_items())

        return Room(rtype)

    # ---------- UI ----------
    def draw_text(self, text, x, y, color=WHITE, font=None):
        surf = (font or self.font).render(text, True, color)
        self.screen.blit(surf, (x, y))

    def draw_center_text(self, text, y, color=WHITE, font=None):
        f = font or self.font
        surf = f.render(text, True, color)
        rect = surf.get_rect(center=(WIDTH//2, y))
        self.screen.blit(surf, rect)

    def draw_bar(self, x, y, w, h, pct, fg, bg):
        pct = max(0, min(1, pct))
        pygame.draw.rect(self.screen, bg, (x, y, w, h), border_radius=6)
        pygame.draw.rect(self.screen, fg, (x, y, int(w*pct), h), border_radius=6)
        pygame.draw.rect(self.screen, GREY, (x, y, w, h), 2, border_radius=6)

    def render_item_choices(self):
        opts = self.current_room.item_options
        if len(opts) < 2: return
        w, h = 280, 140
        gap = 40
        x1 = WIDTH//2 - w - gap//2
        x2 = WIDTH//2 + gap//2
        y = HEIGHT//2 - h//2
        # Box 1
        pygame.draw.rect(self.screen, (35,35,35), (x1, y, w, h), border_radius=12)
        pygame.draw.rect(self.screen, GREY, (x1, y, w, h), 2, border_radius=12)
        self.draw_text("[1] " + opts[0].name, x1+14, y+10, opts[0].color)
        self.draw_text(opts[0].description, x1+14, y+40)
        # Box 2
        pygame.draw.rect(self.screen, (35,35,35), (x2, y, w, h), border_radius=12)
        pygame.draw.rect(self.screen, GREY, (x2, y, w, h), 2, border_radius=12)
        self.draw_text("[2] " + opts[1].name, x2+14, y+10, opts[1].color)
        self.draw_text(opts[1].description, x2+14, y+40)

    def room_title(self) -> str:
        return {
            RoomType.STARTER: "Salle: Départ",
            RoomType.ENEMY: "Salle: Ennemi",
            RoomType.BOSS: "Salle: Boss",
            RoomType.HEAL: "Salle: Soin",
            RoomType.ITEM: "Salle: Bonus (Objets)",
        }[self.current_room.type]

    def controls_hint(self) -> str:
        if self.state == GameState.FIGHTING:
            return "ESPACE: attaquer | F: combat auto/stop | N: salle suivante si vaincu"
        elif self.state == GameState.EXPLORING:
            if self.current_room.type == RoomType.ITEM and not self.current_room.cleared:
                return "Choisissez un objet: 1 ou 2 | Gauche/Droite pour bouger | Z/↑ pour SAUTER | Entrez dans la PORTE"
            if self.current_room.type == RoomType.STARTER:
                return "Bienvenue ! Gauche/Droite pour bouger | Z/↑ pour SAUTER | Entrez par la PORTE pour commencer."
            return "Gauche/Droite: bouger | Z/↑: SAUTER | E: interagir | Entrez dans la PORTE"
        elif self.state == GameState.RESOLVED:
            return "N: salle suivante | Gauche/Droite + SAUT jusqu'à la PORTE"
        elif self.state == GameState.GAME_OVER:
            return "R: recommencer | Échap: quitter"
        return ""

    # ---------- Rendu ----------
    def render(self):
        # fond simple + cadre
        self.screen.fill(MID)
        pygame.draw.rect(self.screen, (25, 25, 25),
                         (ROOM_PADDING, ROOM_PADDING, WIDTH-2*ROOM_PADDING, HEIGHT-2*ROOM_PADDING),
                         border_radius=14)
        pygame.draw.rect(self.screen, GREY,
                         (ROOM_PADDING, ROOM_PADDING, WIDTH-2*ROOM_PADDING, HEIGHT-2*ROOM_PADDING),
                         2, border_radius=14)

        # sol
        ground_rect = pygame.Rect(ROOM_PADDING+10, self.ground_y, WIDTH-2*(ROOM_PADDING+10), 12)
        pygame.draw.rect(self.screen, (90, 90, 90), ground_rect, border_radius=4)

        # porte
        pygame.draw.rect(self.screen, BLUE, self.door_rect, border_radius=8)
        self.draw_text("PORTE", self.door_rect.x + 6, self.door_rect.y - 24, BLUE, self.font)

        # joueur
        if self.spr_player:
            rect = self.spr_player.get_rect(midbottom=(int(self.player.pos.x), int(self.ground_y)))
            self.screen.blit(self.spr_player, rect.topleft)
        else:
            pygame.draw.circle(self.screen, GREEN, (int(self.player.pos.x), int(self.player.pos.y)), self.player.size)

        # ennemi
        if self.current_room.enemy and not self.current_room.cleared:
            e = self.current_room.enemy
            e_draw_x = int(e.pos.x)
            e_draw_y = int(self.ground_y - e.size)  # sommet du rectangle
            rect = pygame.Rect(e_draw_x - e.size//2, self.ground_y - e.size, e.size, e.size)
            pygame.draw.rect(self.screen, e.color, rect, border_radius=6)
            top_y = rect.top
            self.draw_bar(e_draw_x - 50, top_y - 10, 100, 8, e.hp / e.max_hp,
                          ORANGE if e.is_boss else RED, (40,40,40))
            self.draw_center_text(f"{e.name} ({e.tier})", top_y - 24, (230,200,200))

        # HUD
        self.draw_text(f"PV: {self.player.hp}/{self.player.max_hp}", ROOM_PADDING + 10, 14)
        self.draw_bar(ROOM_PADDING + 10, 36, 220, 14, self.player.hp / self.player.max_hp, GREEN, (40,40,40))
        self.draw_text(f"ATK: {self.player.attack}", ROOM_PADDING + 250, 14)
        self.draw_text(
            f"Crit {int(self.player.crit_chance*100)}%  LS {int(self.player.lifesteal*100)}%  Bloc {int(self.player.block_chance*100)}%  Épines {self.player.thorns}",
            ROOM_PADDING + 330, 14
        )
        self.draw_text(f"Ennemis vaincus: {self.player.kills} | Boss vaincus: {self.player.boss_kills}", ROOM_PADDING + 10, 60)

        # Inventaire (compact)
        inv_y = ROOM_PADDING + 10
        x0 = WIDTH - ROOM_PADDING - 260
        self.draw_text("Objets:", x0, inv_y)
        for i, it in enumerate(self.player.inventory[-7:]):
            self.draw_text(f"• {it.name}", x0, inv_y + 20 + i*18, it.color)

        # Titre & messages
        self.draw_center_text(self.room_title(), HEIGHT - 90, YELLOW, self.bigfont)
        self.draw_center_text(self.current_room.message, HEIGHT - 60, WHITE)
        self.draw_center_text(self.controls_hint(), HEIGHT - 36, (200,200,200))

        # Choix d'items
        if self.current_room.type == RoomType.ITEM and not self.current_room.cleared:
            self.render_item_choices()

        # Log
        x = ROOM_PADDING + 10
        y = HEIGHT - 150
        for i, line in enumerate(self.turn_log[-4:]):
            self.draw_text(line, x, y + i*18, (210,210,210))

        # Game over overlay
        if self.state == GameState.GAME_OVER:
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill((0,0,0,160))
            self.screen.blit(overlay, (0,0))
            self.draw_center_text("GAME OVER", HEIGHT//2 - 40, RED, self.bigfont)
            self.draw_center_text(
                f"Ennemis vaincus: {self.player.kills} | Boss vaincus: {self.player.boss_kills}",
                HEIGHT//2, WHITE
            )
            self.draw_center_text("R pour recommencer, Échap pour quitter", HEIGHT//2 + 40, (220,220,220))

        pygame.display.flip()

    # ---------- Input & logique ----------
    def handle_input(self):
        keys = pygame.key.get_pressed()

        # Mouvement horizontal
        move_x = 0
        if keys[pygame.K_LEFT] or keys[pygame.K_q]:
            move_x -= 1
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            move_x += 1
        self.player.vel.x = MOVE_SPEED * move_x

        # Saut
        if (keys[pygame.K_UP] or keys[pygame.K_z]) and self.player.on_ground(self.ground_y):
            self.player.vel.y = -JUMP_FORCE

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()

            if event.type == pygame.KEYDOWN:
                if self.state == GameState.GAME_OVER:
                    if event.key == pygame.K_r:
                        self.restart()
                    if event.key == pygame.K_ESCAPE:
                        pygame.quit(); sys.exit()
                elif self.state == GameState.FIGHTING:
                    if event.key == pygame.K_SPACE:
                        self.player_attack_round()
                    if event.key == pygame.K_f:
                        self.auto_fight = not self.auto_fight
                else:
                    if self.current_room.type == RoomType.ITEM and not self.current_room.cleared:
                        if event.key == pygame.K_1:
                            self.choose_item(0)
                        if event.key == pygame.K_2:
                            self.choose_item(1)
                    if event.key == pygame.K_n:
                        self.try_next_room()
                    if event.key == pygame.K_e:
                        self.try_interact_room()

    def try_interact_room(self):
        r = self.current_room
        if r.cleared: return
        if r.type == RoomType.HEAL:
            healed = self.player.heal_percent(0.15)
            self.turn_log.append(f"+{healed} PV (15%).")
            r.cleared = True
            self.state = GameState.RESOLVED
        elif r.type == RoomType.ENEMY:
            self.state = GameState.FIGHTING
            self.turn_log.append("Le combat commence. Vous attaquez d'abord !")
        elif r.type == RoomType.BOSS:
            self.state = GameState.FIGHTING
            self.turn_log.append("Le combat de BOSS commence. Bonne chance !")
        elif r.type in (RoomType.ITEM, RoomType.STARTER):
            pass

    def choose_item(self, idx):
        opts = self.current_room.item_options
        if 0 <= idx < len(opts) and not self.current_room.cleared:
            item = opts[idx]
            item.apply(self.player)
            self.player.add_item(item)
            self.turn_log.append(f"Vous obtenez: {item.name} !")
            self.current_room.cleared = True
            self.state = GameState.RESOLVED

    def try_next_room(self):
        if self.state == GameState.FIGHTING:
            if self.current_room.enemy and self.current_room.enemy.hp <= 0:
                self.advance_room()
        else:
            if self.player_rect().colliderect(self.door_rect):
                self.advance_room()

    def player_rect(self) -> pygame.Rect:
        """Hitbox joueur pour collision avec la porte."""
        if self.spr_player:
            rect = self.spr_player.get_rect(midbottom=(int(self.player.pos.x), int(self.ground_y)))
            return rect
        # fallback: cercle -> rectangle approximatif
        return pygame.Rect(int(self.player.pos.x - self.player.size),
                           int(self.player.pos.y - self.player.size),
                           self.player.size*2, self.player.size*2)

    def advance_room(self):
        # appliquer la regen de fin de salle (hors STARTER)
        if self.current_room.type != RoomType.STARTER:
            if self.player.regen_on_clear and (self.current_room.cleared or self.current_room.type not in (RoomType.ENEMY, RoomType.BOSS)):
                before = self.player.hp
                self.player.hp = min(self.player.max_hp, self.player.hp + self.player.regen_on_clear)
                gained = self.player.hp - before
                if gained > 0:
                    self.turn_log.append(f"Repos: +{gained} PV.")
            self.rooms_cleared += 1

        self.current_room = self.generate_room()
        self.state = GameState.EXPLORING
        # reposition joueur au sol, côté gauche
        self.player.pos.update(ROOM_PADDING + 120, self.ground_y - 0.1)
        self.turn_log.append(f"Nouvelle salle: {self.room_title().split(': ')[1]}")

    def player_attack_round(self):
        r = self.current_room
        e = r.enemy
        if not e or r.cleared:
            return

        # Joueur frappe d'abord (crit possible)
        base = random.randint(self.player.attack - 3, self.player.attack + 3)
        base = max(1, base)
        crit = random.random() < self.player.crit_chance
        dmg = base * (2 if crit else 1)
        e.hp = max(0, e.hp - dmg)
        self.turn_log.append(f"Vous frappez pour {dmg}{' (CRIT)' if crit else ''} !")

        # Vol de vie
        if self.player.lifesteal > 0 and dmg > 0:
            heal = int(dmg * self.player.lifesteal)
            if heal > 0:
                old = self.player.hp
                self.player.hp = min(self.player.max_hp, self.player.hp + heal)
                self.turn_log.append(f"Vol de vie: +{self.player.hp - old} PV.")

        if e.hp <= 0:
            self.turn_log.append("L'ennemi est vaincu !")
            if e.is_boss: self.player.boss_kills += 1
            else: self.player.kills += 1
            r.cleared = True
            self.state = GameState.RESOLVED
            return

        # Riposte ennemie (blocage + épines)
        retaliation = random.randint(e.attack - 2, e.attack + 3)
        retaliation = max(1, retaliation)
        if random.random() < self.player.block_chance:
            self.turn_log.append("Blocage parfait ! Aucun dégât.")
            retaliation = 0
        if retaliation > 0:
            self.player.take_damage(retaliation)
            self.turn_log.append(f"Vous subissez {retaliation} dégâts.")
            if self.player.thorns > 0:
                e.hp = max(0, e.hp - self.player.thorns)
                self.turn_log.append(f"Épines: l'ennemi subit {self.player.thorns}.")
                if e.hp <= 0:
                    self.turn_log.append("L'ennemi meurt sur vos épines !")
                    if e.is_boss: self.player.boss_kills += 1
                    else: self.player.kills += 1
                    r.cleared = True
                    self.state = GameState.RESOLVED

        if self.player.hp <= 0:
            self.state = GameState.GAME_OVER
            self.turn_log.append("Vous êtes tombé au combat...")

    def update(self, dt):
        # auto-combat
        if self.state == GameState.FIGHTING and self.auto_fight:
            if not hasattr(self, "_accum"): self._accum = 0
            self._accum += dt
            if self._accum >= 0.5:
                self._accum = 0
                self.player_attack_round()

        # Physique
        self.player.vel.y += GRAVITY * dt
        self.player.pos += self.player.vel * dt

        # limites horizontales
        left = ROOM_PADDING + self.player.size
        right = WIDTH - ROOM_PADDING - self.player.size
        self.player.pos.x = max(left, min(right, self.player.pos.x))

        # sol
        if self.player.on_ground(self.ground_y):
            self.player.snap_to_ground(self.ground_y)

        # placer l'ennemi au sol
        if self.current_room.enemy and not self.current_room.cleared:
            e = self.current_room.enemy
            e.pos.y = self.ground_y - e.size
            e.pos.x = WIDTH//2 + 160

    def restart(self):
        self.player = Player()
        self.spr_player = load_image("player.png", target_h=PLAYER_SPRITE_HEIGHT)
        self.current_room = Room(RoomType.STARTER)
        self.state = GameState.EXPLORING
        self.rooms_cleared = 0
        self.force_boss_next = False
        self.turn_log.clear()
        self.player.pos.update(ROOM_PADDING + 120, self.ground_y - 0.1)

    # ---------- Boucle principale ----------
    def run(self):
        self.turn_log.append("Bienvenue ! Salle de départ : entrez par la PORTE pour commencer l'aventure.")
        while True:
            dt = self.clock.tick(FPS) / 1000.0
            self.handle_input()
            self.update(dt)
            self.render()

# ========= Launch =========
if __name__ == "__main__":
    try:
        Game().run()
    except Exception as e:
        print("Erreur:", e)
        pygame.quit()
        sys.exit(1)
