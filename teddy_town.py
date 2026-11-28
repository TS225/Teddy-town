#!/usr/bin/env python3
"""
TEDDY TOWN v2 - a tiny 3D town where every resident is a teddy bear with cat-like ears.

Requirements:  pip install panda3d
Run:           python teddy_town.py

Controls
  W A S D       walk (relative to camera)       Shift  run
  Space         jump                            R      back to start
  Q / E         rotate camera                   Mouse  hold a button and drag to orbit
  Arrows        orbit camera                    Wheel  zoom
  F1            show / hide help                Esc    quit

Doors slide open by themselves when you (or any bear) get close.
Every building has a furnished interior and staff bears who greet you.
Climb the outside stairs of the Library and the General Store to stand on their roofs.
Everything is generated in code. Physics uses Panda3D's collision system.
"""
import math
import random
import sys
import time

from panda3d.core import (
    loadPrcFileData, Geom, GeomNode, GeomVertexFormat, GeomVertexData,
    GeomVertexWriter, GeomTriangles, Point3, Vec3, BitMask32,
    AmbientLight, DirectionalLight, CollisionTraverser, CollisionNode,
    CollisionBox, CollisionSphere, CollisionRay, CollisionSegment,
    CollisionHandlerPusher, CollisionHandlerGravity, CollisionHandlerQueue,
    TextNode, RescaleNormalAttrib, TransparencyAttrib, ClockObject,
    PNMImage, Texture, TextureStage, TexGenAttrib, TransformState, Mat4, Fog, CompassEffect,
    CardMaker, LineSegs, WindowProperties,
)

loadPrcFileData("", "window-title Teddy Town\nwin-size 1280 720\nsync-video 1\n")

from direct.showbase.ShowBase import ShowBase  # noqa: E402
from direct.gui.OnscreenText import OnscreenText  # noqa: E402
from direct.gui.DirectGui import DirectFrame, DirectButton  # noqa: E402
from direct.gui import DirectGuiGlobals as DGG  # noqa: E402

WALL = BitMask32.bit(1)    # blocks sideways movement
FLOOR = BitMask32.bit(2)   # can be stood on
CAMB = BitMask32.bit(3)    # blocks the camera
GZ = 0.05                  # height of the walkable ground

WOOD = (0.5, 0.33, 0.18)
DWOOD = (0.35, 0.22, 0.12)
CREAMW = (0.93, 0.88, 0.76)
GOLD = (0.85, 0.7, 0.2)
BOOKS = [(0.7, 0.2, 0.2), (0.2, 0.4, 0.7), (0.2, 0.55, 0.3), (0.8, 0.65, 0.2),
         (0.5, 0.3, 0.6), (0.85, 0.85, 0.8), (0.3, 0.25, 0.2)]
GOODS = [(0.9, 0.3, 0.25), (0.95, 0.8, 0.2), (0.3, 0.7, 0.35), (0.3, 0.55, 0.9),
         (0.95, 0.6, 0.2), (0.85, 0.45, 0.7)]
FLOWERS = [(0.95, 0.3, 0.35), (0.98, 0.85, 0.2), (0.95, 0.95, 0.95), (0.7, 0.4, 0.9),
           (0.98, 0.55, 0.15), (0.95, 0.5, 0.7)]

# --------------------------------------------------------------------------
# Dialogs.  Each role has nodes: id -> (text, [(choice, next_node, action), ...]).
# Always exactly three choices.  next_node None ends the chat; "?x" picks
# "x_held" if the player carries something, otherwise "x_none".
# Text can use {greet} {place} {held}.  Action "give:item" hands over an item.
# --------------------------------------------------------------------------
ITEM_NAMES = {"cookie": "a cookie", "apple": "an apple", "honey": "a jar of honey",
              "book": "a library book", "stamp": "a bee stamp", "badge": "an honorary badge"}
ROLE_TITLES = {"librarian": "Librarian", "shopkeeper": "Shopkeeper", "barista": "Barista",
               "waiter": "Waiter", "postal": "Postal clerk", "mayor": "Mayor", "receptionist": "Receptionist",
               "vendor": "Fruit seller", "resident": "Resident", "customer": "Visitor",
               "stroller": "Stroller", "roofer": "Roof watcher", "cat": "Street cat"}
NAMES = ["Maple", "Biscuit", "Cocoa", "Pip", "Waffles", "Mochi", "Fuzz", "Honey", "Clover", "Toffee",
         "Nutmeg", "Button", "Ginger", "Pudding", "Bramble", "Teddy"]
DIALOG = {
    "librarian": {
        "start": ("{greet}! Welcome to the Library. Quiet paws, please.",
                  [("Any book to recommend?", "rec", None), ("Tell me about the town", "town", None), ("Goodbye", None, None)]),
        "again": ("Back again? The shelves missed you, {greet}!",
                  [("Another recommendation?", "rec", None), ("What's new in town?", "town", None), ("Goodbye", None, None)]),
        "rec": ("Try 'The Honey Pot Mystery'. Take my copy, it's free!",
                [("Thank you!", "thanks", "give:book"), ("Tell me about the town", "town", None), ("Maybe later", None, None)]),
        "thanks": ("Enjoy! The roof has a lovely view. Stairs are outside.",
                   [("I'll climb up", None, None), ("Tell me about the town", "town", None), ("Goodbye", None, None)]),
        "town": ("Teddy Town: one fountain, many hugs, zero cats. Officially.",
                 [("With ears like these?", "ears", None), ("Who runs the place?", "mayor", None), ("Goodbye", None, None)]),
        "ears": ("Ha! Cat-like ears run in the family. Pure coincidence.",
                 [("Fair enough", "start", None), ("Who runs the place?", "mayor", None), ("Goodbye", None, None)]),
        "mayor": ("Mayor Bruno, in the Town Hall. The one in the top hat.",
                  [("Thanks, I'll visit", None, None), ("Back to books", "rec", None), ("Goodbye", None, None)]),
    },
    "shopkeeper": {
        "start": ("{greet}! Fresh goods and fair prices at the General Store.",
                  [("What's on sale?", "sale", None), ("Got any honey?", "honey", None), ("Goodbye", None, None)]),
        "again": ("Welcome back to the store! Anything I can find for you?",
                  [("What's on sale?", "sale", None), ("More honey?", "honey", None), ("Goodbye", None, None)]),
        "sale": ("Jam, berries, acorn flour and the finest honey in town.",
                 [("Honey sounds great", "honey", None), ("Just browsing", None, None), ("Goodbye", None, None)]),
        "honey": ("A jar, on the house! Just don't tell the mayor.",
                  [("You're the best!", "start", "give:honey"), ("Any other tips?", "sale", None), ("Goodbye", None, None)]),
    },
    "barista": {
        "start": ("{greet}! Hot chocolate with a warm cookie?",
                  [("A cookie, please!", "cookie", None), ("What's the special?", "special", None), ("Just looking", None, None)]),
        "again": ("Hello again! The oven just beeped. More cookies?",
                  [("Yes, please!", "cookie", None), ("What's the special?", "special", None), ("No thanks", None, None)]),
        "cookie": ("Fresh from the oven. Mind the crumbs near the books!",
                   [("Delicious, thanks!", "start", "give:cookie"), ("What's the special?", "special", None), ("Goodbye", None, None)]),
        "special": ("Honey latte with cinnamon. The mayor's favourite.",
                    [("I'll have a cookie", "cookie", None), ("Maybe later", None, None), ("Goodbye", None, None)]),
    },
    "waiter": {
        "start": ("{greet}! Table for one, or hunting for the barista?",
                  [("Just browsing", "browse", None), ("Heard any gossip?", "gossip", None), ("Goodbye", None, None)]),
        "browse": ("Take your time. The window seats are the coziest.",
                   [("Heard any gossip?", "gossip", None), ("Thanks!", None, None), ("Goodbye", None, None)]),
        "gossip": ("The Post Office bears argue about stamps. The bee one is rare!",
                   [("Ooh, I'll ask them", None, None), ("Anything else?", "browse", None), ("Goodbye", None, None)]),
    },
    "postal": {
        "start": ("{greet}! Letters, parcels, honey-mail. How can I help?",
                  [("Any stamps?", "stamp", None), ("Where's the Town Hall?", "hall", None), ("Goodbye", None, None)]),
        "again": ("Back at the Post Office! Another parcel to send?",
                  [("Any stamps?", "stamp", None), ("Where's the Town Hall?", "hall", None), ("Goodbye", None, None)]),
        "stamp": ("Our rarest: the bee stamp. Keep it, on us!",
                  [("Wow, thank you!", "start", "give:stamp"), ("Where's the Town Hall?", "hall", None), ("Goodbye", None, None)]),
        "hall": ("North along Bear Lane. Look for the clock tower.",
                 [("Thanks!", None, None), ("Any stamps?", "stamp", None), ("Goodbye", None, None)]),
    },
    "receptionist": {
        "start": ("{greet}. Town Hall reception. Do you have an appointment?",
                  [("Just visiting", "visit", None), ("Can I meet the mayor?", "meet", None), ("Goodbye", None, None)]),
        "visit": ("Lovely! Do admire the portraits and the chandelier.",
                  [("Who's in the portraits?", "port", None), ("Can I meet the mayor?", "meet", None), ("Goodbye", None, None)]),
        "port": ("Famous bears of our past. Founder Bear is in the plaza.",
                 [("I saw the statue!", "visit", None), ("Can I meet the mayor?", "meet", None), ("Goodbye", None, None)]),
        "meet": ("He's behind the big desk. Mind the top hat.",
                 [("Thanks!", None, None), ("Any rules?", "visit", None), ("Goodbye", None, None)]),
    },
    "mayor": {
        "start": ("{greet}! Mayor Bruno at your service. Enjoying the town?",
                  [("It's lovely!", "love", None), ("Any job for me?", "?job", None), ("Goodbye", None, None)]),
        "again": ("Ah, our favourite visitor returns! What can I do?",
                  [("Any job for me?", "?job", None), ("It's lovely!", "love", None), ("Goodbye", None, None)]),
        "love": ("Splendid! Do visit the pond to the north-west.",
                 [("Will do", None, None), ("Any job for me?", "?job", None), ("Goodbye", None, None)]),
        "job_none": ("Collect treats from our shops, then come back to me!",
                     [("On it!", None, None), ("It's lovely!", "love", None), ("Goodbye", None, None)]),
        "job_held": ("You carry {held}! A true helper. Take this badge.",
                     [("I'm honoured!", None, "give:badge"), ("Thank you, Mayor", None, "give:badge"), ("Goodbye", None, "give:badge")]),
    },
    "vendor": {
        "start": ("{greet}! Apples, plums, pears, all picked by paw.",
                  [("An apple, please!", "apple", None), ("How's business?", "biz", None), ("Goodbye", None, None)]),
        "again": ("Back for more fruit? Good choice!",
                  [("Another apple!", "apple", None), ("How's business?", "biz", None), ("Goodbye", None, None)]),
        "apple": ("Crunchy and sweet. This one's free for you!",
                  [("Thank you!", "start", "give:apple"), ("How's business?", "biz", None), ("Goodbye", None, None)]),
        "biz": ("Brisk! Everyone loves fruit near the fountain.",
                [("I'll take an apple", "apple", None), ("Nice stall!", None, None), ("Goodbye", None, None)]),
    },
    "resident": {
        "start": ("Oh, a visitor! Welcome to my little home.",
                  [("Lovely place!", "nice", None), ("Any tips for the town?", "tips", None), ("Goodbye", None, None)]),
        "again": ("Hello again! Make yourself comfortable.",
                  [("Lovely place!", "nice", None), ("Any tips?", "tips", None), ("Goodbye", None, None)]),
        "nice": ("Thank you! The cozy corner is my pride and joy.",
                 [("Any tips for the town?", "tips", None), ("Cozy indeed", None, None), ("Goodbye", None, None)]),
        "tips": ("Climb the Library stairs at sunset. Best view around!",
                 [("Good idea", None, None), ("Lovely place!", "nice", None), ("Goodbye", None, None)]),
    },
    "customer": {
        "start": ("{greet}! I come to the {place} every day.",
                  [("Is it any good?", "good", None), ("What brings you here?", "why", None), ("Enjoy!", None, None)]),
        "again": ("Hello again! Still enjoying the {place}.",
                  [("Is it any good?", "good", None), ("What brings you here?", "why", None), ("Enjoy!", None, None)]),
        "good": ("The best spot in town, and the {place} is so peaceful.",
                 [("Good to know", None, None), ("What brings you here?", "why", None), ("Enjoy!", None, None)]),
        "why": ("Good company, comfy seats, no cats. Well, mostly.",
                [("Ha, mostly?", "good", None), ("Fair enough", None, None), ("Enjoy!", None, None)]),
    },
    "stroller": {
        "start": ("{greet}! Lovely day for a walk, isn't it?",
                  [("Where are you off to?", "where", None), ("Any good places?", "places", None), ("Goodbye", None, None)]),
        "held": ("Ooh, is that {held}? Smells wonderful!",
                 [("Want some?", "share", None), ("Sorry, it's mine", "mine", None), ("Goodbye", None, None)]),
        "again": ("Oh, hello again! Seen the fountain jets yet?",
                  [("Where are you off to?", "where", None), ("Any good places?", "places", None), ("Goodbye", None, None)]),
        "where": ("Wherever my paws take me. Maybe the fountain.",
                  [("Any good places?", "places", None), ("Enjoy the walk!", None, None), ("Goodbye", None, None)]),
        "places": ("The Cafe cookies, the Library roof, and the pond!",
                   [("Great ideas", None, None), ("Where are you off to?", "where", None), ("Goodbye", None, None)]),
        "share": ("Aww, thank you! You're the nicest bear in town.",
                  [("Anytime!", None, None), ("Where are you off to?", "where", None), ("Goodbye", None, None)]),
        "mine": ("Ha! Fair. Go on, enjoy it. Mmm.",
                 [("Thanks!", None, None), ("Any good places?", "places", None), ("Goodbye", None, None)]),
    },
    "cat": {
        "start": ("{greet}. A {coat} cat looks up and blinks slowly.",
                  [("Pet the cat", "pet", None), ("Offer a treat", "?treat", None), ("Walk away", None, None)]),
        "again": ("The {coat} cat remembers you and trots over.",
                  [("Pet the cat", "pet", None), ("Offer a treat", "?treat", None), ("Walk away", None, None)]),
        "pet": ("Purrrr... it leans into your paw and kneads the pavement.",
                [("Scratch its chin", "chin", None), ("Pet it again", "pet", None), ("Walk away", None, None)]),
        "chin": ("Its eyes close to slits. This is the best day ever, apparently.",
                 [("Pet the cat", "pet", None), ("Offer a treat", "?treat", None), ("Walk away", None, None)]),
        "treat_none": ("You have no treats. The cat gives you a disappointed look.",
                       [("Pet it instead", "pet", None), ("Sorry, cat", "start", None), ("Walk away", None, None)]),
        "treat_held": ("It sniffs {held}, wrinkles its nose... then purrs anyway.",
                       [("Pet the cat", "pet", None), ("Smile", "start", None), ("Walk away", None, None)]),
    },
    "roofer": {
        "roof": ("{greet}! You climbed up here too? What a view!",
                 [("Best view in town!", "view", None), ("Careful near the edge", "edge", None), ("Goodbye", None, None)]),
        "start": ("Hi down there! Try the stairs by the Library.",
                  [("Stairs? Got it!", None, None), ("What can you see?", "view", None), ("Goodbye", None, None)]),
        "view": ("The fountain, the pond, even the bus stop!",
                 [("Wow", None, None), ("Careful near the edge", "edge", None), ("Goodbye", None, None)]),
        "edge": ("Ha! Bears bounce. Mostly.",
                 [("Mostly?!", "view", None), ("I'll be careful", None, None), ("Goodbye", None, None)]),
    },
}


# --------------------------------------------------------------------------
# Procedural geometry
# --------------------------------------------------------------------------
class Mesh:
    """Tiny helper that accumulates vertices and triangles for one primitive shape.

    Panda3D renders indexed triangle lists ("Geom" objects).  Building one by hand
    needs three vertex writers (position, normal, colour) and a triangle list that
    refers to vertices by index.  `Mesh` hides that bookkeeping: shape builders call
    `v()` to add vertices, `tri()` / `quad()` to connect them, and finally `geom()`
    to obtain a finished `Geom`.  Every vertex of a mesh gets the same flat colour
    (the colour is baked into the vertex data, so no textures are needed).
    """
    def __init__(self, color):
        """Create an empty mesh whose vertices will all carry `color`.

        Args:
            color: (r, g, b) tuple with components in the 0..1 range.  The alpha
                channel is always written as fully opaque; transparency is applied
                later on the NodePath (see `glassify`).
        """
        self.vd = GeomVertexData("m", GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
        self.vw = GeomVertexWriter(self.vd, "vertex")
        self.nw = GeomVertexWriter(self.vd, "normal")
        self.cw = GeomVertexWriter(self.vd, "color")
        self.tris = GeomTriangles(Geom.UHStatic)
        self.n = 0
        self.color = color

    def v(self, p, n, shade=1.0):
        """Append one vertex and return its index.

        Args:
            p: (x, y, z) position of the vertex.
            n: (x, y, z) unit surface normal used for lighting.
            shade: brightness multiplier baked into this vertex's colour (used by
                the organic shapes for soft fur-like shading); 1.0 leaves it unchanged.

        Returns:
            The zero-based index of the new vertex, to be used with `tri()`.
        """
        self.vw.addData3(p[0], p[1], p[2])
        self.nw.addData3(n[0], n[1], n[2])
        c = self.color
        self.cw.addData4(min(1.0, c[0] * shade), min(1.0, c[1] * shade), min(1.0, c[2] * shade), 1.0)
        self.n += 1
        return self.n - 1

    def tri(self, a, b, c):
        """Add one triangle that connects three previously created vertices.

        Args:
            a, b, c: vertex indices as returned by `v()`.  Counter-clockwise order
                (seen from outside) marks the front face; the whole scene is rendered
                two-sided, so a wrong winding does not make faces disappear.
        """
        self.tris.addVertices(a, b, c)

    def quad(self, pts, n):
        """Add a flat four-corner face as two triangles sharing one normal.

        Args:
            pts: four (x, y, z) corner positions in counter-clockwise order.
            n: the face normal shared by all four vertices (flat shading).
        """
        i = [self.v(p, n) for p in pts]
        self.tri(i[0], i[1], i[2])
        self.tri(i[0], i[2], i[3])

    def geom(self):
        """Finish the mesh and return a Panda3D `Geom` ready to be put in a GeomNode.

        Returns:
            A `Geom` that uses the accumulated vertex data and the triangle list.
        """
        g = Geom(self.vd)
        g.addPrimitive(self.tris)
        return g


def _fur_shade(p, n):
    """Return a brightness factor that gives organic shapes volume and a fur-like mottling.

    Flat vertex colours look like plastic.  This bakes a soft, ambient-occlusion
    style gradient into the vertices: surfaces that face down (under bellies,
    chins, between legs) are about 12 % darker than surfaces that face up, and a
    deterministic pseudo-random +/-2.5 % flicker is added so the surface looks
    like short plush fur instead of a perfectly uniform material.

    Args:
        p: (x, y, z) vertex position in the shape's unit space (seeds the noise).
        n: (x, y, z) unit normal; its Z component decides the up/down gradient.

    Returns:
        A multiplier (about 0.86 - 1.05) applied to the vertex colour.
    """
    h = (math.sin(p[0] * 127.1 + p[1] * 311.7 + p[2] * 74.7) * 43758.5453) % 1.0
    return min(1.06, 0.88 + 0.12 * (0.5 + 0.5 * n[2]) + 0.05 * (h - 0.5))


def _revolve(m, profile, segs=24):
    """Add a smooth surface of revolution to mesh `m`.

    Soft, rounded bodies (limbs, ears, pear-shaped torsos) are produced by
    spinning a 2D outline around the Z axis.  The outline is a list of
    (radius, z) points from bottom to top.  Normals are derived from the local
    slope of the outline, so the surface is smoothly shaded without creases,
    and points with radius 0 become proper poles with straight up/down normals.

    Args:
        m: the `Mesh` receiving the vertices and triangles.
        profile: list of (radius, z) tuples ordered from low z to high z.
        segs: number of segments around the axis (24 gives a round silhouette).
    """
    ring, npts = segs + 1, len(profile)
    for i, (r, z) in enumerate(profile):
        if r <= 1e-6:
            nr, nz = 0.0, (-1.0 if i == 0 else 1.0)
        else:
            a, b = profile[max(i - 1, 0)], profile[min(i + 1, npts - 1)]
            dr, dz = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dr, dz) or 1.0
            nr, nz = dz / ln, -dr / ln
        for j in range(ring):
            ph = 2 * math.pi * j / segs
            c, s = math.cos(ph), math.sin(ph)
            p, n = (r * c, r * s, z), (nr * c, nr * s, nz)
            m.v(p, n, _fur_shade(p, n))
    for i in range(npts - 1):
        for j in range(segs):
            a = i * ring + j
            b = a + ring
            m.tri(a, b, a + 1)
            m.tri(a + 1, b, b + 1)


def _profile(fn, n=22):
    """Sample an outline function into (radius, z) points for `_revolve`.

    Points are clustered towards both ends (cosine spacing) so rounded caps
    get enough vertices to look smooth while the straight middle stays cheap.

    Args:
        fn: function z -> radius for z in 0..1.
        n: number of intervals.

    Returns:
        List of (radius, z) tuples, z running from 0 to 1.
    """
    pts = []
    for k in range(n + 1):
        z = (1 - math.cos(math.pi * k / n)) / 2
        pts.append((max(0.0, fn(z)), z))
    return pts


def heart_points(n):
    """Return `n` (x, z) points around the outline of a classic cartoon heart.

    The outline comes from the well-known parametric heart curve
        x = 16 sin^3(t),  z = 13 cos t - 5 cos 2t - 2 cos 3t - cos 4t
    which gives two round lobes at the top, a notch between them and a point at
    the bottom.  The points are centred on the origin and normalised so the
    heart is exactly 1 unit wide (x from -0.5 to 0.5) and 1 unit tall
    (z from -0.5 to 0.5); callers scale it to the size they need.

    Args:
        n: number of outline points (more = smoother edge).

    Returns:
        List of (x, z) tuples going once around the outline.
    """
    def raw(t):
        """Un-normalised heart-curve point for parameter t."""
        return (16 * math.sin(t) ** 3,
                13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))

    dense = [raw(2 * math.pi * i / 720)[1] for i in range(720)]
    zmin, zmax = min(dense), max(dense)
    zc, h = (zmin + zmax) / 2, zmax - zmin
    out = []
    for i in range(n):
        x, z = raw(2 * math.pi * i / n)
        out.append((x / 32.0, (z - zc) / h))
    return out


def rrect_points(r=0.18, k=6):
    """Return the outline of a unit rounded rectangle (used for the dungaree bib).

    Args:
        r: corner radius as a fraction of the unit size.
        k: number of segments per rounded corner.

    Returns:
        List of (x, z) points, counter-clockwise, spanning -0.5..0.5 in both axes.
    """
    pts = []
    for corner, (sx, sz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for j in range(k + 1):
            a = math.radians(90 * corner + 90.0 * j / k)
            pts.append((sx * (0.5 - r) + r * math.cos(a), sz * (0.5 - r) + r * math.sin(a)))
    return pts


def _extrude(m, pts, cz=0.0):
    """Build a flat slab from a 2D outline in the XZ plane.

    The slab is one unit thick along Y (from y=-0.5 to y=+0.5, so scaling Y gives
    the thickness) and has a perfectly flat front face at y=+0.5 facing forward,
    plus smooth side walls.  The front face is a triangle fan from the point
    (0, cz), so the outline must be star-shaped around that point (true for both
    the heart and the rounded rectangle).  The back face is omitted because it is
    always hidden against the cloth or body.

    Args:
        m: the `Mesh` receiving the geometry.
        pts: list of (x, z) outline points in counter-clockwise order.
        cz: Z of the fan centre.
    """
    n = len(pts)
    centre = m.v((0, 0.5, cz), (0, 1, 0))
    front = [m.v((x, 0.5, z), (0, 1, 0)) for x, z in pts]
    for i in range(n):
        m.tri(centre, front[i], front[(i + 1) % n])
    sf, sb = [], []
    for i, (x, z) in enumerate(pts):
        px, pz = pts[i - 1]
        qx, qz = pts[(i + 1) % n]
        nx, nz = qz - pz, -(qx - px)
        if nx * x + nz * (z - cz) < 0:      # make the side normal point away from the centre
            nx, nz = -nx, -nz
        ln = math.hypot(nx, nz) or 1.0
        nx, nz = nx / ln, nz / ln
        sf.append(m.v((x, 0.5, z), (nx, 0, nz)))
        sb.append(m.v((x, -0.5, z), (nx, 0, nz)))
    for i in range(n):
        j = (i + 1) % n
        m.tri(sf[i], sb[i], sf[j])
        m.tri(sf[j], sb[i], sb[j])


def build_geom(kind, color):
    """Generate the raw triangle mesh for one of the basic shapes.

    Every object in the town (walls, furniture, bears, cats, trees ...) is made
    from a handful of primitives that are scaled, rotated and coloured at
    placement time.  The shapes are authored at unit size so a plain
    `setScale` turns them into any dimensions:

      * "box"    - unit cube centred on the origin (six flat faces);
      * "sphere" - unit-radius UV sphere (14 stacks x 24 slices, smooth normals); spheres
                   smaller than 3 cm automatically use the light "sphere_lo" (6 x 10);
      * "cone"   - base radius 1 at z=0 narrowing to an apex at z=1;
      * "cyl"    - radius 1 cylinder from z=0 to z=1 with a top cap;
      * "prism"  - gable-roof wedge, ridge along X at the top;
      * "pear"   - soft egg/pear shape, wide at the bottom (z=-1) and narrower at the
                   top, used for plush bodies, heads and thighs (flip it with roll 180);
      * "barrel" - rounded tube from z=0 to z=1 (superellipse profile): cat torso
                   core, tail segments, metatarsus bones;
      * "limb"   - like "barrel" but tapering, thick at z=1 and 32 % thinner at z=0;
      * "ear"    - soft pointed ear/triangle, base radius 1 at z=0 and a rounded tip
                   at z=1 (also used flipped for the cat's triangular nose);
      * "torus"  - doughnut (major radius 1, minor 0.35) used for the scarf and collars;
      * "heart"  - flat cartoon heart (1 x 1 in X/Z, 1 thick in Y, flat front face at +Y)
                   for sewn-on heart patches;
      * "rrect"  - flat rounded-rectangle slab (same layout) for dungaree bibs;
      * "tuft"   - slim six-sided cone along +Y (base radius 1 at y=0, apex at y=1): fur
                   tufts, whiskers, claws and fangs.

    The organic shapes ("sphere", "pear", "barrel", "limb", "ear", "torus") carry
    baked fur-style shading (see `_fur_shade`).

    Args:
        kind: one of the shape names above.
        color: (r, g, b) vertex colour for the whole mesh.

    Returns:
        A finished `Geom`.
    """
    m = Mesh(color)
    if kind == "box":  # unit cube centred on origin
        faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
                 ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
                 ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (0, 1, 0), (1, 0, 0))]
        for n, u, w in faces:
            pts = []
            for su, sw in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                pts.append(tuple(0.5 * n[k] + 0.5 * su * u[k] + 0.5 * sw * w[k] for k in range(3)))
            m.quad(pts, n)
    elif kind in ("sphere", "sphere_lo"):  # unit radius; "_lo" is a light version for tiny parts
        st, sl = (14, 24) if kind == "sphere" else (6, 10)
        for i in range(st + 1):
            th = math.pi * i / st
            for j in range(sl + 1):
                ph = 2 * math.pi * j / sl
                p = (math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th))
                m.v(p, p, _fur_shade(p, p))
        for i in range(st):
            for j in range(sl):
                a = i * (sl + 1) + j
                b = a + sl + 1
                m.tri(a, b, a + 1)
                m.tri(a + 1, b, b + 1)
    elif kind == "cone":  # base radius 1 at z=0, apex at z=1
        sg = 16
        for j in range(sg):
            a0, a1 = 2 * math.pi * j / sg, 2 * math.pi * (j + 1) / sg
            am = (a0 + a1) / 2
            nz = 0.5
            l = math.sqrt(1 + nz * nz)
            i0 = m.v((math.cos(a0), math.sin(a0), 0), (math.cos(a0) / l, math.sin(a0) / l, nz / l))
            i1 = m.v((math.cos(a1), math.sin(a1), 0), (math.cos(a1) / l, math.sin(a1) / l, nz / l))
            i2 = m.v((0, 0, 1), (math.cos(am) / l, math.sin(am) / l, nz / l))
            m.tri(i0, i1, i2)
    elif kind == "cyl":  # radius 1, z from 0 to 1, with top cap
        sg = 16
        for j in range(sg):
            a0, a1 = 2 * math.pi * j / sg, 2 * math.pi * (j + 1) / sg
            n0, n1 = (math.cos(a0), math.sin(a0), 0), (math.cos(a1), math.sin(a1), 0)
            b0 = m.v((n0[0], n0[1], 0), n0)
            b1 = m.v((n1[0], n1[1], 0), n1)
            t1 = m.v((n1[0], n1[1], 1), n1)
            t0 = m.v((n0[0], n0[1], 1), n0)
            m.tri(b0, b1, t1)
            m.tri(b0, t1, t0)
            c = m.v((0, 0, 1), (0, 0, 1))
            c0 = m.v((n0[0], n0[1], 1), (0, 0, 1))
            c1 = m.v((n1[0], n1[1], 1), (0, 0, 1))
            m.tri(c, c0, c1)
    elif kind == "prism":  # gable roof: x -0.5..0.5, y -0.5..0.5, ridge at y=0,z=1
        A, B, C = (-.5, -.5, 0), (-.5, .5, 0), (-.5, 0, 1)
        A2, B2, C2 = (.5, -.5, 0), (.5, .5, 0), (.5, 0, 1)
        m.tri(*[m.v(p, (-1, 0, 0)) for p in (A, B, C)])
        m.tri(*[m.v(p, (1, 0, 0)) for p in (A2, C2, B2)])
        m.quad([B, B2, C2, C], (0, 0.6, 0.8))
        m.quad([A2, A, C, C2], (0, -0.6, 0.8))
    elif kind == "pear":  # soft egg: wider at the bottom
        pts = []
        for k in range(25):
            a = math.pi * k / 24
            z = -math.cos(a)
            pts.append((math.sin(a) * (1 - 0.16 * z), z))
        _revolve(m, pts, 28)
    elif kind == "barrel":  # rounded tube
        _revolve(m, _profile(lambda z: (1 - abs(2 * z - 1) ** 3) ** (1 / 3), 16), 16)
    elif kind == "limb":  # tapering rounded tube, thick end at z=1
        _revolve(m, _profile(lambda z: (0.68 + 0.32 * z) * (1 - abs(2 * z - 1) ** 3) ** (1 / 3), 16), 18)
    elif kind == "ear":  # soft pointed ear with a rounded tip
        _revolve(m, _profile(lambda z: (1 - z) ** 0.85, 14), 16)
    elif kind == "heart":  # flat cartoon heart slab, front face at +Y
        _extrude(m, heart_points(48))
    elif kind == "rrect":  # flat rounded-rectangle slab, front face at +Y
        _extrude(m, rrect_points())
    elif kind == "tuft":  # slim fur tuft / whisker / fang pointing along +Y
        sg = 6
        for j in range(sg):
            a0, a1 = 2 * math.pi * j / sg, 2 * math.pi * (j + 1) / sg
            am = (a0 + a1) / 2

            def tn(a):
                """Outward-and-forward normal of the tuft surface at angle `a`."""
                return (math.cos(a) * 0.9, 0.45, math.sin(a) * 0.9)

            i0 = m.v((math.cos(a0), 0, math.sin(a0)), tn(a0))
            i1 = m.v((math.cos(a1), 0, math.sin(a1)), tn(a1))
            i2 = m.v((0, 1, 0), tn(am))
            m.tri(i0, i1, i2)
    elif kind == "torus":  # doughnut ring
        nu, nv, minor = 28, 14, 0.35
        for i in range(nu + 1):
            u = 2 * math.pi * i / nu
            for j in range(nv + 1):
                v = 2 * math.pi * j / nv
                p = ((1 + minor * math.cos(v)) * math.cos(u), (1 + minor * math.cos(v)) * math.sin(u), minor * math.sin(v))
                n = (math.cos(v) * math.cos(u), math.cos(v) * math.sin(u), math.sin(v))
                m.v(p, n, _fur_shade(p, n))
        for i in range(nu):
            for j in range(nv):
                a = i * (nv + 1) + j
                b = a + nv + 1
                m.tri(a, b, a + 1)
                m.tri(a + 1, b, b + 1)
    return m.geom()


_cache = {}


def prim(parent, kind, color, pos=(0, 0, 0), scale=(1, 1, 1), hpr=(0, 0, 0)):
    """Create a coloured primitive shape as a child of `parent` and return it.

    Geometry for each (shape, colour) pair is built once and cached in `_cache`,
    so placing hundreds of identical boxes costs almost nothing.

    Args:
        parent: NodePath that will own the new shape.
        kind: "box", "sphere", "cone", "cyl" or "prism" (see `build_geom`).
        color: (r, g, b) fur/paint colour.
        pos: (x, y, z) position relative to `parent`.
        scale: (sx, sy, sz) size factors; for boxes these are the full edge
            lengths, for spheres the three radii.
        hpr: (heading, pitch, roll) rotation in degrees.

    Returns:
        The NodePath of the new shape, so callers can tweak its state further
        (transparency, light-off ...).
    """
    if kind == "sphere" and max(scale) < 0.03:   # tiny spheres (eye glints, follicle dots, claws) need few polygons
        kind = "sphere_lo"
    key = (kind, tuple(color))
    if key not in _cache:
        _cache[key] = build_geom(kind, tuple(color))
    gn = GeomNode(kind)
    gn.addGeom(_cache[key])
    np = parent.attachNewNode(gn)
    np.setPos(*pos)
    np.setScale(*scale)
    np.setHpr(*hpr)
    return np


def glassify(np, alpha=0.35):
    """Make a NodePath see-through, like window glass or a soft shadow.

    Args:
        np: the NodePath to modify.
        alpha: opacity from 0 (invisible) to 1 (solid); the colour scale's alpha
            is what actually fades the object.

    Returns:
        The same NodePath, to allow call chaining.
    """
    np.setTransparency(TransparencyAttrib.MAlpha)
    np.setColorScale(1, 1, 1, alpha)
    return np


# --------------------------------------------------------------------------
# Teddy bear (with cat-like pointy ears, optional hat / glasses / apron / sash)
# --------------------------------------------------------------------------
FURS = [(0.62, 0.42, 0.25), (0.85, 0.65, 0.35), (0.92, 0.85, 0.72), (0.42, 0.28, 0.18),
        (0.62, 0.62, 0.65), (0.85, 0.5, 0.25), (0.95, 0.93, 0.9), (0.55, 0.35, 0.3)]
SCARVES = [(0.85, 0.15, 0.2), (0.15, 0.4, 0.85), (0.2, 0.7, 0.35), (0.95, 0.75, 0.1),
           (0.6, 0.25, 0.75), (0.95, 0.5, 0.7)]


def mix(c, d, t):
    """Linearly blend two colours.

    Args:
        c, d: (r, g, b) colour tuples.
        t: blend factor; 0 returns `c`, 1 returns `d`, 0.5 is the midpoint.

    Returns:
        The blended (r, g, b) tuple.
    """
    return tuple(c[i] * (1 - t) + d[i] * t for i in range(3))


# Fur tufts are drawn at one tenth of their nominal size so the fur reads as a soft, fine
# pile instead of visible spikes.  Every fur tuft goes through this factor.
FUR_SCALE = 0.1


def scatter_tufts(parent, color, center, radii, n, length, width, keep=None, comb=(0, 0, 0), tint=0.12):
    """Grow short fur tufts over the surface of an ellipsoid.

    Real fur breaks up the smooth silhouette of a plush or an animal.  This
    helper scatters `n` slim cone-shaped tufts (the "tuft" primitive, which
    points along +Y) evenly over an ellipsoid using a Fibonacci spiral, so the
    coverage is regular but never looks like a grid.  Every tuft is oriented
    along the local surface normal, optionally "combed" in a direction (for
    example downwards for plush fur, or backwards along a cat's spine), and has
    a randomised length and a slightly lighter tint.

    Args:
        parent: node that receives the tufts (normally a rigid group that is
            flattened afterwards, which keeps this cheap to draw).
        color: (r, g, b) base fur colour.
        center: (x, y, z) centre of the ellipsoid in the parent's space.
        radii: (rx, ry, rz) radii of the ellipsoid.
        n: number of candidate tuft positions on the whole ellipsoid.
        length: nominal tuft length (multiplied by FUR_SCALE = 0.1 when drawn); each tuft varies by +/-30 %.
        width: nominal tuft base radius (multiplied by FUR_SCALE = 0.1 when drawn).
        keep: optional function taking the unit-sphere direction (ux, uy, uz)
            and returning False to leave that spot bare (e.g. the face).
        comb: (x, y, z) vector added to the unit normal to lean the fur.
        tint: how much (0..1) a tuft may be lightened towards white.
    """
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        zf = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(max(0.0, 1 - zf * zf))
        th = golden * i
        u = (r * math.cos(th), r * math.sin(th), zf)
        if keep is not None and not keep(u):
            continue
        p = (center[0] + radii[0] * u[0] * 0.97, center[1] + radii[1] * u[1] * 0.97,
             center[2] + radii[2] * u[2] * 0.97)
        nx, ny, nz = u[0] / radii[0], u[1] / radii[1], u[2] / radii[2]
        ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        nx, ny, nz = nx / ln + comb[0], ny / ln + comb[1], nz / ln + comb[2]
        ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        nx, ny, nz = nx / ln, ny / ln, nz / ln
        h = math.degrees(math.atan2(-nx, ny))
        pitch = math.degrees(math.asin(max(-1.0, min(1.0, nz))))
        col = mix(color, (1, 1, 1), tint * random.random())
        prim(parent, "tuft", col, p, (width * FUR_SCALE, length * FUR_SCALE * random.uniform(0.7, 1.3), width * FUR_SCALE),
             (h, pitch, 0))


def stitch_ring(parent, color, center, rx, rz, n=10, size=0.014):
    """Draw a hand-sewn seam: a ring of small dashes around an ellipse.

    Plush toys have visible stitching around sewn-on patches.  The dashes are
    placed on an ellipse lying in the XZ plane at the Y of `center`, and each is
    rotated to follow the ellipse's tangent so the ring reads as a running stitch.

    Args:
        parent: node that receives the dashes.
        color: (r, g, b) thread colour.
        center: (x, y, z) centre of the ellipse.
        rx, rz: horizontal and vertical radii of the ellipse.
        n: number of dashes.
        size: length of one dash.
    """
    for k in range(n):
        a = 2 * math.pi * k / n
        x = center[0] + rx * math.cos(a)
        z = center[2] + rz * math.sin(a)
        roll = -math.degrees(math.atan2(rz * math.cos(a), -rx * math.sin(a)))
        prim(parent, "box", color, (x, center[1], z), (size, 0.005, 0.005), (0, 0, roll))


# Iris colour gradients (inner ring -> outer ring) that the bears' eyes fade between.  Light blue
# indoors; cyan/green in sunlight outdoors.  They are applied as colour scales on white iris layers.
INDOOR_IRIS = [(0.2, 0.36, 0.62), (0.34, 0.56, 0.9), (0.6, 0.8, 1.0), (0.86, 0.95, 1.0)]    # limbal, outer, mid, inner
OUTDOOR_IRIS = [(0.04, 0.32, 0.34), (0.14, 0.62, 0.5), (0.2, 0.86, 0.76), (0.6, 0.97, 0.72)]
DUNGAREE_COLORS = [(0.25, 0.4, 0.7), (0.8, 0.2, 0.2), (0.95, 0.75, 0.15), (0.25, 0.6, 0.35), (0.6, 0.35, 0.7)]


def sew_heart(parent, color, thread, pos, size=(0.15, 0.14), thick=0.03):
    """Sew a traditional cartoon heart patch (nearly flat) with a running stitch.

    The patch is the flat "heart" slab, so its front surface is flat and the
    outline is crisp.  A ring of small thread-coloured dashes is laid just inside
    the edge (every other outline segment, which reads as a running stitch).

    Args:
        parent: node the patch is attached to (its local axes: +Y is outwards).
        color: (r, g, b) fabric colour of the heart.
        thread: (r, g, b) colour of the stitches.
        pos: (x, y, z) centre of the patch in the parent's space.
        size: (width, height) of the heart.
        thick: thickness along Y; the front face is at pos.y + thick / 2.
    """
    x0, y0, z0 = pos
    prim(parent, "heart", color, pos, (size[0], thick, size[1]))
    fy = y0 + thick / 2 + 0.002
    n = 36
    pts = heart_points(n)
    sx, sz = size[0] * 0.84, size[1] * 0.84
    for k in range(0, n, 2):
        (xa, za), (xb, zb) = pts[k], pts[(k + 1) % n]
        ax, az, bx, bz = x0 + xa * sx, z0 + za * sz, x0 + xb * sx, z0 + zb * sz
        roll = -math.degrees(math.atan2(bz - az, bx - ax))
        prim(parent, "box", thread, ((ax + bx) / 2, fy, (az + bz) / 2),
             (math.hypot(bx - ax, bz - az) * 0.9, 0.004, 0.006), (0, 0, roll))


def stitch_line(parent, color, p0, p1, n, size=0.012):
    """Lay a straight running stitch of `n` dashes from p0 to p1 (both (x, y, z) in the XZ plane at fixed y)."""
    for k in range(n):
        t = (k + 0.5) / n
        pos = (p0[0] + (p1[0] - p0[0]) * t, p0[1], p0[2] + (p1[2] - p0[2]) * t)
        roll = -math.degrees(math.atan2(p1[2] - p0[2], p1[0] - p0[0]))
        prim(parent, "box", color, pos, (size, 0.005, 0.005), (0, 0, roll))


def strap(parent, color, p0, p1, width=0.05, thick=0.02):
    """Place a flat cloth strap (a long thin box) from point p0 to point p1.

    Used for the dungaree shoulder straps: several short segments following the
    chest and shoulder surface join into one continuous strap.

    Args:
        parent: node that receives the strap.
        color: (r, g, b) cloth colour.
        p0, p1: (x, y, z) end points in the parent's space.
        width, thick: width and thickness of the strap.
    """
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    length = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-6
    h = math.degrees(math.atan2(-dx, dy))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, dz / length))))
    prim(parent, "box", color, ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2, (p0[2] + p1[2]) / 2),
         (width, length + 0.01, thick), (h, pitch, 0))


class Bear:
    """A teddy bear built from soft organic shapes - the town's main resident.

    Anatomy (all authored at roughly 1.55 m tall, feet on the ground, facing +Y):
    legs and arms hang from pivot nodes so they can swing; a round body with a
    lighter belly and a tail; a scarf; and a head with a snout, nose, eyes,
    whiskers and tall triangular cat-like ears with pink insides.  Optional
    accessories (chef/postal cap/top hat, glasses, apron, mayor's sash) turn a
    plain bear into a shopkeeper, clerk, mayor and so on.  The same class is used
    for the player, walking townsfolk, roof watchers and shop staff.
    """
    def __init__(self, parent, fur, scarf, hat=None, glasses=False, apron=None, sash=None, dungarees=None):
        """Build the complete bear model under `parent`.

        Args:
            parent: NodePath the bear is attached to.
            fur: (r, g, b) main fur colour; the belly, snout and paw pads are derived
                from it by blending towards cream.
            scarf: (r, g, b) colour of the scarf around the neck.
            hat: None, "chef", "cap" (postal pillbox cap) or "top" (top hat).
            glasses: draw round reading glasses in front of the eyes.
            apron: optional (r, g, b) apron colour hung over the belly.
            sash: optional (r, g, b) diagonal ceremonial sash (used by the mayor).
        dungarees: optional (r, g, b) colour; if given the bear wears children's dungarees
            (bib with a stitched heart, shoulder straps with gold buttons, short trouser legs).
        """
        self.root = parent.attachNewNode("bear")
        m = self.model = self.root.attachNewNode("model")
        self.sitting, self.talking = False, False
        self.seed = random.uniform(0, 50)             # desynchronises blinking / breathing between bears
        self.eyes, self.brows = [], []
        self.iris = []                                # per eye: the four tintable iris layers
        self.env = self.env_target = 1.0              # 0 = indoors (light blue eyes), 1 = outdoors (cyan/green)
        light = mix(fur, (0.95, 0.88, 0.75), 0.55)    # belly / muzzle / pad colour
        deep = mix(fur, (0.12, 0.06, 0.03), 0.5)      # darker fur: eye sockets, brows, patches
        stitch = mix(fur, (0.05, 0.03, 0.02), 0.75)   # thread colour for seams
        dark = (0.1, 0.07, 0.06)
        inner = mix(fur, (0.95, 0.6, 0.68), 0.6)      # inner ear: fur tinted pink
        heart = (0.8, 0.12, 0.2)
        denim = dungarees
        if denim:
            dthread = mix(denim, (1.0, 0.92, 0.55), 0.75)        # contrasting topstitching
            if denim[0] > 0.7 and denim[1] < 0.4:                # red dungarees get a pale pink heart
                heart = (0.98, 0.8, 0.86)

        def muzzle_y(x, z):
            """Y coordinate of the muzzle's front surface at sideways offset x and height z (head space)."""
            return 0.215 + 0.115 * math.sqrt(max(0.01, 1 - (x / 0.13) ** 2 - ((z + 0.075) / 0.1) ** 2))

        # soft blob shadow on the ground
        sh = prim(self.root, "cyl", (0, 0, 0), pos=(0, 0, 0.03), scale=(0.45, 0.4, 0.01))
        glassify(sh, 0.3)
        sh.setLightOff()

        # --- legs: plump tapering thighs, rounded feet, sole + toe pads with stitched toes, knee patches ---
        self.leg_l = m.attachNewNode("legL"); self.leg_l.setPos(-0.17, 0, 0.42)
        self.leg_r = m.attachNewNode("legR"); self.leg_r.setPos(0.17, 0, 0.42)
        for leg in (self.leg_l, self.leg_r):
            g = leg.attachNewNode("parts")
            prim(g, "limb", fur, (0, 0.0, -0.43), (0.16, 0.17, 0.46))
            prim(g, "sphere", fur, (0, 0.075, -0.345), (0.125, 0.17, 0.085))               # rounded foot
            prim(g, "sphere", light, (0, 0.06, -0.412), (0.095, 0.14, 0.022))              # sole patch
            prim(g, "sphere", light, (0, 0.145, -0.36), (0.09, 0.085, 0.052))              # toe end
            for k in (-1, 0, 1):                                                           # three stitched toes
                prim(g, "box", stitch, (k * 0.034, 0.222, -0.352), (0.005, 0.014, 0.036), (0, 0, k * -9))
            if denim:                                                                       # short dungaree legs with a turned-up cuff
                prim(g, "limb", denim, (0, 0, -0.27), (0.2, 0.21, 0.31))
                prim(g, "torus", mix(denim, (1, 1, 1), 0.2), (0, 0, -0.27), (0.138, 0.148, 0.045))
                stitch_line(g, dthread, (-0.09, 0.167, -0.2), (0.09, 0.167, -0.2), 8)                # hem stitching
            else:
                prim(g, "sphere", mix(fur, deep, 0.35), (0, 0.15, -0.12), (0.07, 0.025, 0.08))  # sewn knee patch
                stitch_ring(g, stitch, (0, 0.172, -0.12), 0.075, 0.085, 11)
            scatter_tufts(g, fur, (0, 0, -0.2), (0.17, 0.17, 0.24), 16, 0.045, 0.014, keep=lambda u: u[1] < 0.2)
            g.flattenStrong()

        # --- arms: shoulder ball, tapering limb, paw pad with stitched fingers, fur tufts ---
        self.arm_l = m.attachNewNode("armL"); self.arm_l.setPos(-0.3, 0, 0.98)
        self.arm_r = m.attachNewNode("armR"); self.arm_r.setPos(0.3, 0, 0.98)
        for arm in (self.arm_l, self.arm_r):
            g = arm.attachNewNode("parts")
            prim(g, "sphere", fur, (0, 0, 0), (0.115, 0.115, 0.115))
            prim(g, "limb", fur, (0, 0, -0.4), (0.105, 0.105, 0.42))
            prim(g, "sphere", light, (0, 0.078, -0.33), (0.062, 0.03, 0.075))               # paw pad
            for k in (-1, 0, 1):
                prim(g, "box", stitch, (k * 0.02, 0.108, -0.305), (0.004, 0.012, 0.03), (0, 0, k * -9))
            scatter_tufts(g, fur, (0, 0, -0.2), (0.11, 0.11, 0.22), 14, 0.04, 0.012, keep=lambda u: u[1] < 0.3)
            g.flattenStrong()

        # --- torso: pear body, belly patch with a stitched seam, sewn heart, fluffy tail, scarf, tufts ---
        tg = self.torso = m.attachNewNode("torso")
        prim(tg, "pear", fur, (0, 0, 0.75), (0.31, 0.28, 0.37))
        prim(tg, "sphere", light, (0, 0.2, 0.7), (0.21, 0.11, 0.26))
        for k in range(0 if denim else 5):                                                  # belly seam stitches (below the heart)
            z = 0.5 + k * 0.055
            yf = 0.2 + 0.11 * math.sqrt(max(0.0, 1 - ((z - 0.7) / 0.26) ** 2))
            prim(tg, "box", stitch, (0, yf + 0.002, z), (0.004, 0.006, 0.03))
        if denim:
            # children's dungarees: trouser shell, bib with stitched outline + heart, shoulder straps, gold buttons
            prim(tg, "pear", denim, (0, 0, 0.56), (0.335, 0.305, 0.215))
            prim(tg, "cyl", mix(denim, (1, 1, 1), 0.15), (0, 0, 0.71), (0.325, 0.295, 0.055))    # waistband
            bib = tg.attachNewNode("bib")
            bib.setPos(0, 0.282, 0.84)
            bib.setP(12)                                                                         # leans back with the chest
            prim(bib, "rrect", denim, (0, 0, 0), (0.3, 0.06, 0.27))
            stitch_line(bib, dthread, (-0.12, 0.0325, 0.12), (0.12, 0.0325, 0.12), 8)
            stitch_line(bib, dthread, (-0.12, 0.0325, -0.12), (0.12, 0.0325, -0.12), 8)
            stitch_line(bib, dthread, (-0.135, 0.0325, -0.1), (-0.135, 0.0325, 0.1), 6)
            stitch_line(bib, dthread, (0.135, 0.0325, -0.1), (0.135, 0.0325, 0.1), 6)
            sew_heart(bib, heart, (0.97, 0.9, 0.85), (0, 0.032, 0.0), (0.15, 0.14), 0.02)
            for sx in (-1, 1):
                prim(bib, "sphere", GOLD, (sx * 0.11, 0.034, 0.115), (0.017, 0.012, 0.017))      # gold buttons
                pts = [(0.11, 0.29, 0.962), (0.12, 0.19, 1.04), (0.13, 0.02, 1.14), (0.13, -0.15, 1.07),
                       (0.12, -0.25, 0.91), (0.12, -0.275, 0.8)]
                for q in range(len(pts) - 1):
                    a_, b_ = pts[q], pts[q + 1]
                    strap(tg, denim, (sx * a_[0], a_[1], a_[2]), (sx * b_[0], b_[1], b_[2]))
        else:
            hn = tg.attachNewNode("heartnode")
            hn.setPos(0, 0.275, 0.855)
            hn.setP(10)                                                                          # follows the slope of the chest
            sew_heart(hn, heart, (0.97, 0.9, 0.85), (0, 0, 0), (0.15, 0.14), 0.03)              # traditional flat cartoon heart
        prim(tg, "sphere", fur, (0, -0.27, 0.55), (0.1, 0.1, 0.1))                          # tail pom
        scatter_tufts(tg, fur, (0, -0.27, 0.55), (0.1, 0.1, 0.1), 14, 0.04, 0.014)
        prim(tg, "sphere", fur, (0, 0.0, 1.03), (0.22, 0.2, 0.12))                          # shoulders blend into neck
        scatter_tufts(tg, fur, (0, 0, 0.75), (0.31, 0.28, 0.37), 55, 0.05, 0.015,
                      keep=lambda u: u[1] < 0.35 and u[2] > -0.5, comb=(0, 0, -0.45))
        prim(tg, "torus", scarf, (0, 0.01, 1.04), (0.2, 0.19, 0.2))                         # rolled scarf
        prim(tg, "limb", scarf, (0.1, 0.19, 0.7), (0.075, 0.04, 0.3))                       # hanging scarf end
        if apron:
            prim(tg, "sphere", apron, (0, 0.3, 0.68), (0.19, 0.035, 0.22))
            prim(tg, "sphere", apron, (0, 0.285, 0.95), (0.1, 0.03, 0.07))
        if sash:
            prim(tg, "box", sash, (0, 0.285, 0.82), (0.07, 0.05, 0.75), (0, 0, 35))
        tg.flattenStrong()

        # --- head: pear skull, cheek puffs + blush, muzzle, nose with shine, stitched smile, whiskers, tufts ---
        head = self.head = m.attachNewNode("head")
        head.setPos(0, 0, 1.3)
        hg = head.attachNewNode("parts")
        prim(hg, "pear", fur, (0, 0.02, 0), (0.29, 0.27, 0.25))
        prim(hg, "sphere", light, (0, 0.215, -0.075), (0.13, 0.115, 0.1))                   # muzzle
        prim(hg, "pear", dark, (0, 0.322, -0.03), (0.05, 0.035, 0.036), (0, 0, 180))        # embroidered nose
        prim(hg, "sphere", (1, 1, 1), (0.016, 0.349, -0.012), (0.011, 0.007, 0.008)).setLightOff()  # nose shine
        prim(hg, "box", stitch, (0, muzzle_y(0, -0.088) + 0.002, -0.088), (0.006, 0.006, 0.05))      # philtrum seam
        for s in (-1, 1):
            prim(hg, "sphere", fur, (s * 0.17, 0.09, -0.07), (0.1, 0.1, 0.09))              # cheek puffs
            prim(hg, "sphere", mix(fur, (1.0, 0.5, 0.55), 0.45), (s * 0.148, 0.232, -0.03), (0.045, 0.02, 0.035))  # blush
            for k, dx in enumerate((0.02, 0.04, 0.06, 0.078)):                              # stitched smile
                z = -0.118 + 5.0 * dx * dx
                ang = math.degrees(math.atan(10 * dx))
                prim(hg, "box", stitch, (s * dx, muzzle_y(dx, z) + 0.002, z), (0.022, 0.006, 0.006), (0, 0, -s * ang))
            for k in range(3):                                                              # whiskers on dotted roots
                wx = s * 0.075
                wz = -0.06 - 0.025 * (k - 1)
                wy = muzzle_y(wx, wz)
                prim(hg, "sphere", dark, (wx, wy, wz), (0.008, 0.008, 0.008))
                prim(hg, "tuft", (0.96, 0.96, 0.93), (wx, wy, wz), (0.0045, 0.26, 0.0045),
                     (math.degrees(math.atan2(-s * 1.0, 0.4)), -6 - (k - 1) * 7, 0))
            # cat-like ears: soft pointed shape with a rounded tip, pink inside with fluffy tufts, blended into the skull
            prim(hg, "sphere", fur, (s * 0.16, 0.0, 0.16), (0.095, 0.075, 0.07))
            prim(hg, "ear", fur, (s * 0.165, 0, 0.17), (0.115, 0.055, 0.27), (0, 0, s * 12))
            prim(hg, "ear", inner, (s * 0.165, 0.03, 0.18), (0.07, 0.04, 0.2), (0, 0, s * 12))
            for k in range(5):
                prim(hg, "tuft", light, (s * (0.165 + 0.004 * k), 0.05, 0.13 + 0.05 * k), (0.012 * FUR_SCALE, 0.035 * FUR_SCALE, 0.012 * FUR_SCALE), (0, 55, 0))
        for k in range(5):                                                                  # cowlick between the ears
            prim(hg, "tuft", fur, ((k - 2) * 0.014, 0.04, 0.245), (0.012 * FUR_SCALE, 0.07 * FUR_SCALE, 0.012 * FUR_SCALE),
                 ((k - 2) * 14, 62 + (k % 2) * 10, 0))
        scatter_tufts(hg, fur, (0, 0.02, 0), (0.29, 0.27, 0.25), 70, 0.045, 0.014,
                      keep=lambda u: u[1] < 0.3 and u[2] > -0.6)                             # fluffy rim around the face
        if glasses:
            g, cz = (0.1, 0.1, 0.12), 0.06
            for s in (-1, 1):
                cx = s * 0.105
                prim(hg, "box", g, (cx, 0.295, cz + 0.062), (0.15, 0.012, 0.014))
                prim(hg, "box", g, (cx, 0.295, cz - 0.062), (0.15, 0.012, 0.014))
                prim(hg, "box", g, (cx - 0.075, 0.295, cz), (0.014, 0.012, 0.13))
                prim(hg, "box", g, (cx + 0.075, 0.295, cz), (0.014, 0.012, 0.13))
            prim(hg, "box", g, (0, 0.295, cz + 0.02), (0.06, 0.012, 0.014))
        if hat == "chef":
            prim(hg, "cyl", (0.97, 0.97, 0.95), (0, 0, 0.2), (0.1, 0.1, 0.2))
            prim(hg, "sphere", (0.97, 0.97, 0.95), (0, 0, 0.45), (0.14, 0.14, 0.11))
        elif hat == "cap":
            prim(hg, "cyl", (0.15, 0.25, 0.6), (0, 0.02, 0.22), (0.11, 0.11, 0.1))
            prim(hg, "box", (0.08, 0.1, 0.2), (0, 0.13, 0.23), (0.2, 0.12, 0.02))
            prim(hg, "sphere", GOLD, (0, 0.125, 0.3), (0.035, 0.015, 0.035))
        elif hat == "top":
            prim(hg, "cyl", (0.08, 0.08, 0.1), (0, 0, 0.2), (0.11, 0.11, 0.3))
            prim(hg, "cyl", (0.08, 0.08, 0.1), (0, 0, 0.2), (0.17, 0.17, 0.02))
            prim(hg, "cyl", (0.7, 0.1, 0.15), (0, 0, 0.22), (0.115, 0.115, 0.05))
        hg.flattenStrong()

        # --- animated face parts (separate nodes): glass-bead eyes that blink, expressive brows, mouth ---
        for s in (-1, 1):
            eye = head.attachNewNode("eye")
            eye.setPos(s * 0.105, 0.235, 0.06)
            eye.setH(-s * 10)
            eg = eye.attachNewNode("parts")                                                  # static parts of the eye
            lidc = mix(fur, deep, 0.25)
            prim(eg, "sphere", deep, (0, -0.006, 0), (0.068, 0.03, 0.06))                    # shadowed socket
            prim(eg, "sphere", (0.97, 0.96, 0.94), (0, 0.004, 0), (0.058, 0.03, 0.043))       # white of the eye (sclera)
            prim(eg, "sphere", (0.9, 0.55, 0.55), (-s * 0.052, 0.008, -0.004), (0.011, 0.014, 0.013))   # pink tear duct
            prim(eg, "sphere", lidc, (0, 0.008, 0.052), (0.068, 0.034, 0.022))               # upper eyelid
            prim(eg, "sphere", lidc, (0, 0.006, -0.05), (0.062, 0.03, 0.018))                # lower eyelid
            for k in range(7):                                                               # upper lashes
                u = (k - 3) / 3.0
                dx, dy, dz = 0.5 * u, 0.5, 0.75
                ln = math.sqrt(dx * dx + dy * dy + dz * dz)
                prim(eg, "tuft", (0.1, 0.07, 0.06), (u * 0.05, 0.034, 0.031 + 0.01 * u * u), (0.0018, 0.022, 0.0018),
                     (math.degrees(math.atan2(-dx, dy)), math.degrees(math.asin(dz / ln)), 0))
            prim(eg, "sphere", (0.01, 0.01, 0.012), (0, 0.0318, 0), (0.011, 0.0145, 0.011))   # deep black pupil
            prim(eg, "sphere", (1, 1, 1), (0.012, 0.0455, 0.013), (0.0085, 0.004, 0.0085)).setLightOff()      # main glint
            prim(eg, "sphere", (1, 1, 1), (-0.009, 0.0452, -0.011), (0.0035, 0.003, 0.0035)).setLightOff()    # small glint
            eg.flattenStrong()
            layers = []                                                                      # tintable iris layers (limbal -> inner)
            for ring, (rx, y) in enumerate(((0.034, 0.026), (0.031, 0.0275), (0.0245, 0.029), (0.016, 0.0305))):
                lay = eye.attachNewNode("iris%d" % ring)
                prim(lay, "sphere", (0.82, 0.82, 0.82) if ring == 2 else (1, 1, 1), (0, y, 0),
                     (rx, 0.012 + 0.0005 * ring, rx))
                if ring == 2:                                                                # radial fibres of the iris
                    for k in range(14):
                        a_ = 2 * math.pi * k / 14
                        prim(lay, "box", (1, 1, 1), (math.cos(a_) * 0.0165, y + 0.0116, math.sin(a_) * 0.0165),
                             (0.0085, 0.0012, 0.0016), (0, 0, -math.degrees(a_)))
                layers.append(lay)
            self.iris.append(layers)
            self.eyes.append(eye)
            brow = head.attachNewNode("brow")
            brow.setPos(s * 0.105, 0.225, 0.135)
            bg = brow.attachNewNode("parts")
            prim(bg, "sphere", deep, (0, 0, 0), (0.05, 0.016, 0.013), (0, 0, -s * 14))      # soft eyebrow bar
            bg.flattenStrong()
            self.brows.append(brow)
        self.mouth = head.attachNewNode("mouth")                                            # opens while talking
        self.mouth.setPos(0, muzzle_y(0, -0.135) - 0.018, -0.135)
        mg = self.mouth.attachNewNode("parts")
        prim(mg, "sphere", (0.06, 0.02, 0.02), (0, 0, 0), (0.05, 0.03, 0.042))
        prim(mg, "sphere", (0.85, 0.4, 0.45), (0, 0.006, -0.02), (0.03, 0.022, 0.018))
        mg.flattenStrong()
        self._tint_eyes()

    def set_outdoor(self, outdoor, instant=False):
        """Tell the bear whether it is outdoors in sunlight or indoors.

        The irises fade between two colour gradients: light blue indoors and
        cyan/green in sunlight.  The fade runs in `_expression`; `instant=True`
        skips it (used when a bear is created inside a building).

        Args:
            outdoor: True for sunlight, False for indoors.
            instant: jump to the new colours immediately instead of fading.
        """
        self.env_target = 1.0 if outdoor else 0.0
        if instant:
            self.env = self.env_target
            self._tint_eyes()

    def _tint_eyes(self):
        """Apply the current indoor/outdoor blend to all iris layers.

        Each of the four iris layers (dark limbal ring, outer, mid with radial
        fibres, bright inner ring) is a white shape whose colour scale is
        interpolated between INDOOR_IRIS and OUTDOOR_IRIS by `self.env`, which
        keeps the radial gradient while changing the hue.
        """
        for layers in self.iris:
            for k, node in enumerate(layers):
                c = mix(INDOOR_IRIS[k], OUTDOOR_IRIS[k], self.env)
                node.setColorScale(c[0], c[1], c[2], 1)

    def _expression(self, t, wave):
        """Animate the bear's face and chest: blinking, eyebrows, mouth and breathing.

        Everything is derived from the clock so it needs no state:
          * blink - every ~3.9 s (offset per bear by `seed`) the eyes squash to 8 %
            of their height for 0.13 s;
          * eyebrows - raised by 1.4 cm when the bear waves or talks (surprised /
            friendly look) and relaxed otherwise;
          * mouth - while `talking` is True it opens and closes about twice a
            second with an irregular rhythm, otherwise it stays closed;
          * eye colour - the iris gradient fades between indoor (light blue) and outdoor (cyan/green);
          * breathing - the torso swells and shrinks by about 1.2 % every ~3 s.

        Args:
            t: absolute time in seconds (the game clock).
            wave: True when the bear is waving (also raises the eyebrows).
        """
        if abs(self.env - self.env_target) > 1e-3:           # fade the iris colour between indoor and outdoor light
            self.env += (self.env_target - self.env) * min(1.0, ClockObject.getGlobalClock().getDt() * 2.5)
            self._tint_eyes()
        lid = 0.08 if (t + self.seed) % 3.9 < 0.13 else 1.0
        for e in self.eyes:
            e.setSz(lid)
        up = 0.014 if (wave or self.talking) else 0.0
        for b in self.brows:
            b.setZ(0.135 + up)
        opening = 0.25 + 0.75 * abs(math.sin(t * 12 + self.seed)) * abs(math.sin(t * 5.3)) if self.talking else 0.0
        self.mouth.setSz(0.03 + opening)
        self.torso.setSz(1.0 + 0.012 * math.sin(t * 2.1 + self.seed))

    def animate(self, phase, amount, wave=False):
        """Pose the bear for one frame: walking, standing idle, waving or sitting.

        Walking swings the legs and arms in opposite phase and bobs the body.  When
        `self.sitting` is set (customers on chairs) the legs are held forward and the
        hands rest in the lap, with only a gentle head tilt.

        Args:
            phase: animation angle in radians; the caller advances it with time or
                distance travelled.
            amount: 0 for standing still up to 1 for a full-stride walk; scales limb
                swing and body bob.
            wave: if True the right arm is raised and waves (used when greeting).
        """
        self._expression(ClockObject.getGlobalClock().getFrameTime(), wave)
        if self.sitting:  # sitting pose: legs forward, hands on lap
            self.leg_l.setP(85)
            self.leg_r.setP(85)
            self.arm_l.setP(25)
            self.arm_r.setP(140 + math.sin(phase * 2.2) * 20 if wave else 25)
            self.head.setR(math.sin(phase * 0.5) * 3)
            return
        s = math.sin(phase) * 40 * amount
        self.leg_l.setP(s)
        self.leg_r.setP(-s)
        self.arm_l.setP(-s * 0.8)
        if wave:
            self.arm_r.setP(140 + math.sin(phase * 2.2) * 20)
        else:
            self.arm_r.setP(s * 0.8)
        self.model.setZ(abs(math.sin(phase)) * 0.04 * amount)
        self.head.setR(math.sin(phase * 0.5) * 3 * (1 - amount))


# --------------------------------------------------------------------------
# NPC teddy bears: walkers, roof wavers, staff, seated customers
# --------------------------------------------------------------------------
def build_graph():
    """Build the street network that walkers and cats follow.

    The network is a set of waypoints along the sidewalks: two east-west lines at
    y = +/-6 and two north-south lines at x = +/-6, plus a short connection along the
    plaza in front of the Town Hall.  Consecutive waypoints on a line are linked
    both ways, so the result is an undirected graph stored as an adjacency list.
    Because the lines run along clear sidewalks, a bear or cat that only travels
    from node to node never walks through a building.

    Returns:
        dict mapping (x, y) -> list of neighbouring (x, y) nodes.
    """
    adj = {}
    lines = [[(x, y) for x in (-38, -6, 6, 38)] for y in (-6, 6)]
    lines += [[(x, y) for y in (-36, -6, 6, 22)] for x in (-6, 6)]
    lines += [[(-6, 22), (6, 22)]]
    for ln in lines:
        for a, b in zip(ln, ln[1:]):
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)
    return {k: list(v) for k, v in adj.items()}


class Npc:
    """Behaviour wrapper for a Bear that is not controlled by the player.

    An Npc runs in one of four modes:
      * "walk"  - strolls from waypoint to waypoint on the street graph, pausing
                  to wave now and then;
      * "post"  - stands on a roof and waves, slowly turning from side to side;
      * "staff" - stays at its workplace (behind a counter, at a desk ...) and
                  turns to greet the player when they come near;
      * "sit"   - same as staff, but seated on a chair or bench.
    While a dialog is open (`freeze`), walkers and roof bears stop and face the
    player.  Each Npc also stores its dialog `role`, display `name` and how many
    times it has already chatted with the player (`visits`).
    """
    def __init__(self, bear, graph=None, pos=(0, 0, 0), face=0.0, mode="post"):
        """Wrap `bear` with behaviour and place it in the world.

        Args:
            bear: the `Bear` to control.
            graph: street graph from `build_graph()`; if given the Npc is a walker and
                starts at a random waypoint, otherwise it is placed at `pos`.
            pos: (x, y, z) start position for non-walkers.
            face: heading in degrees the bear looks at when it is idle.
            mode: "post", "staff" or "sit" for non-walkers (walkers are always "walk").
        """
        self.bear = bear
        self.graph = graph
        self.mode = "walk" if graph else mode
        self.phase = random.uniform(0, 6.28)
        self.speed = random.uniform(1.3, 2.2)
        self.wait = 0.0
        self.wave = False
        self.base_h = face
        self.role, self.name, self.visits, self.freeze = "resident", random.choice(NAMES), 0, False
        if self.mode == "sit":
            bear.sitting = True
        if graph:
            self.node = random.choice(list(graph))
            self.prev = None
            bear.root.setPos(self.node[0] + random.uniform(-1, 1), self.node[1] + random.uniform(-1, 1), GZ)
            self.pick_next()
        else:
            bear.root.setPos(*pos)
            bear.root.setH(face)

    def pick_next(self):
        """Choose the next waypoint of a walking bear.

        The bear picks a random neighbour of its current waypoint, avoiding an
        immediate U-turn unless it stands at a dead end.  The destination is jittered
        by up to 1.2 m sideways so several bears do not walk in an exact line.
        """
        opts = [n for n in self.graph[self.node] if n != self.prev] or self.graph[self.node]
        self.prev = self.node
        self.node = random.choice(opts)
        self.target = Vec3(self.node[0] + random.uniform(-1.2, 1.2),
                           self.node[1] + random.uniform(-1.2, 1.2), GZ)

    def update(self, dt, t, player_pos):
        """Advance this NPC by one frame.

        Depending on the mode this turns the bear towards the player (staff and
        seated bears greet nearby players with a wave), makes roof bears wave, or
        moves a walker along its path with a smooth turn and walking animation.  A
        walker that has reached its target pauses for a random time and sometimes
        waves before choosing the next waypoint.  If the NPC is in a conversation
        (`freeze`) it stops and faces the player.

        Args:
            dt: seconds since the previous frame.
            t: absolute game time in seconds (drives idle animation).
            player_pos: the player's current position (Point3).
        """
        b = self.bear
        b.talking = self.freeze          # bear's mouth moves while chatting
        if self.freeze and self.mode in ("walk", "post"):  # talking: stop and face the player
            rp = b.root.getPos()
            a = math.degrees(math.atan2(-(player_pos.x - rp.x), player_pos.y - rp.y))
            cur = b.root.getH()
            b.root.setH(cur + ((a - cur + 180) % 360 - 180) * min(1.0, dt * 6))
            b.animate(t * 2 + self.phase, 0, wave=(self.mode == "post"))
            return
        if self.mode == "post":  # standing on a roof, waving
            b.root.setH(self.base_h + math.sin(t * 0.4 + self.phase) * 25)
            b.animate(t * 3 + self.phase, 0, wave=math.sin(t * 0.3 + self.phase) > 0)
            return
        if self.mode in ("staff", "sit"):  # stay put, greet the player when close
            rp = b.root.getPos()
            dx, dy = player_pos.x - rp.x, player_pos.y - rp.y
            near = dx * dx + dy * dy < 30 and abs(player_pos.z - rp.z) < 2.5
            want = self.base_h
            if near:
                a = math.degrees(math.atan2(-dx, dy))
                diff = (a - self.base_h + 180) % 360 - 180
                want = self.base_h + max(-80, min(80, diff))
            cur = b.root.getH()
            b.root.setH(cur + ((want - cur + 180) % 360 - 180) * min(1.0, dt * 5))
            b.animate(t * 2.5 + self.phase, 0, wave=near)
            return
        if self.wait > 0:
            self.wait -= dt
            b.animate(t * 2.5, 0, wave=self.wave)
            if self.wait <= 0:
                self.wave = False
                self.pick_next()
            return
        pos = b.root.getPos()
        d = self.target - pos
        d.z = 0
        dist = d.length()
        if dist < 0.3:
            self.wait = random.uniform(0.5, 3.0)
            self.wave = random.random() < 0.35
            return
        d /= dist
        b.root.setPos(pos + d * self.speed * dt)
        want = math.degrees(math.atan2(-d.x, d.y))
        diff = (want - b.root.getH() + 180) % 360 - 180
        b.root.setH(b.root.getH() + diff * min(1.0, dt * 8))
        self.phase += dt * self.speed * 1.8
        b.animate(self.phase, 1.0)


# --------------------------------------------------------------------------
# Street cats
#
# The cats are modelled with real feline proportions (a house cat is about
# 25-30 cm at the shoulder and 45-50 cm from chest to rump, plus a 25-30 cm
# tail).  The model is authored in metres with the nose pointing along +Y and
# is then uniformly enlarged by CAT_SCALE so the animals remain visible from
# the third-person camera.  Anatomy that is reproduced:
#   * a long, flexible torso made of chest / waist / rump ellipsoids with
#     separate shoulder blades and hip bulges, narrower than it is long;
#   * a short neck and a broad, rounded skull (wider than tall) with cheeks,
#     whisker pads, a small muzzle, chin, a pink triangular nose and a mouth;
#   * almond eyes with a coloured iris, a vertical slit pupil, a dark lid
#     rim and a glint of light;
#   * tall triangular ears set high and wide, with pink inner ears, that can
#     twitch independently;
#   * four rows of whiskers (vibrissae) per cheek and brow whiskers;
#   * forelegs that are straight columns (upper arm, forearm, paw with toes);
#   * hind legs with the characteristic Z shape (big thigh, angled shin,
#     vertical metatarsus ("hock") and a forward-pointing paw);
#   * a long, tapering, nine-segment tail that can swish, curl or stand up;
#   * several coat patterns: solid, tabby stripes, calico patches, tuxedo
#     (white bib, socks and muzzle) and Siamese colour points.
# --------------------------------------------------------------------------
CAT_SCALE = 1.35
CAT_NAMES = ["Mochi", "Pepper", "Luna", "Simba", "Smokey", "Tigger", "Oreo", "Marmalade",
             "Shadow", "Misty", "Nala", "Poppy", "Whiskers", "Salem", "Ziggy", "Clementine"]

_W = (0.97, 0.96, 0.94)   # white fur
_PT = (0.3, 0.2, 0.15)    # Siamese "points" (dark brown)
CAT_COATS = [
    dict(name="black", base=(0.06, 0.06, 0.07), eyes=(0.72, 0.86, 0.18), pattern="solid",
         nose=(0.22, 0.15, 0.16)),
    dict(name="ginger tabby", base=(0.9, 0.55, 0.22), accent=(0.66, 0.33, 0.1), eyes=(0.85, 0.68, 0.15),
         pattern="tabby", tip=(0.66, 0.33, 0.1)),
    dict(name="grey tabby", base=(0.58, 0.59, 0.63), accent=(0.3, 0.31, 0.35), eyes=(0.45, 0.72, 0.3),
         pattern="tabby", tip=(0.3, 0.31, 0.35)),
    dict(name="brown tabby", base=(0.48, 0.34, 0.2), accent=(0.19, 0.12, 0.07), eyes=(0.88, 0.7, 0.2),
         pattern="tabby", tip=(0.19, 0.12, 0.07)),
    dict(name="white", base=_W, eyes=(0.35, 0.6, 0.92), pattern="solid", muzzle=_W, paw=_W, chest=_W,
         nose=(0.95, 0.65, 0.7)),
    dict(name="calico", base=_W, accent=(0.9, 0.52, 0.16), accent2=(0.07, 0.07, 0.08), eyes=(0.45, 0.75, 0.3),
         pattern="calico", muzzle=_W, paw=_W, chest=_W, nose=(0.95, 0.65, 0.7)),
    dict(name="tuxedo", base=(0.06, 0.06, 0.07), eyes=(0.8, 0.85, 0.2), pattern="solid", paw=_W,
         muzzle=_W, chest=_W, nose=(0.9, 0.6, 0.65)),
    dict(name="siamese", base=(0.93, 0.87, 0.76), eyes=(0.3, 0.55, 0.95), pattern="solid", ear=_PT, paw=_PT,
         leg=_PT, tail=_PT, mask=_PT, muzzle=_PT, nose=(0.4, 0.27, 0.25)),
    dict(name="blue-grey", base=(0.5, 0.55, 0.63), eyes=(0.4, 0.8, 0.35), pattern="solid", nose=(0.45, 0.4, 0.45)),
]

# Torso ellipsoids as (centre y, centre z, radius x, radius y, radius z).
TORSO = [(0.12, 0.28, 0.080, 0.11, 0.095),   # chest (deepest part of the body)
         (0.00, 0.27, 0.070, 0.12, 0.082),   # waist (narrowest part)
         (-0.14, 0.27, 0.078, 0.11, 0.088)]  # rump


def torso_profile(y):
    """Return the body's cross-section at distance `y` along the spine.

    The torso is built from three overlapping ellipsoids (see TORSO).  Coat
    markings such as tabby stripes need to hug the surface, so they must know
    how big and how high the body is at a given position.  For every ellipsoid
    that covers `y` this evaluates the circle/ellipse radius at that slice
    (r * sqrt(1 - ((y - cy) / ry) ** 2)) and keeps the tallest one.

    Args:
        y: position along the body axis in model metres (positive = forward).

    Returns:
        A tuple (centre_z, radius_x, radius_z) describing the slice.
    """
    best = (0.27, 0.06, 0.07)
    for cy, cz, rx, ry, rz in TORSO:
        if abs(y - cy) < ry:
            f = math.sqrt(1 - ((y - cy) / ry) ** 2)
            if rz * f > best[2]:
                best = (cz, rx * f, rz * f)
    return best


class Cat:
    """An anatomically proportioned cat that roams the streets of Teddy Town.

    A Cat owns its 3D model (built in `_build`) and its behaviour.  The
    behaviour is a tiny state machine:

      * "walk"  - strolls along the same street graph the teddy bears use,
                  with a diagonal four-beat walking gait and a gently
                  swaying tail;
      * "sit"   - sits on its haunches, tail curled around its feet, looks
                  around and twitches its ears;
      * "flee"  - bolts away at a gallop if the player comes too close
                  (shy cats) or runs towards it (all cats).

    While the player is chatting with the cat it sits, faces the player and
    holds its tail up in a friendly "question mark".

    The class deliberately exposes the same small interface as `Npc`
    (`update`, `root`, `bear`, `name`, `role`, `visits`, `freeze`) so the
    game's dialog and hint code can treat cats and bears uniformly.
    """

    def __init__(self, parent, coat, graph):
        """Create one cat, build its model and place it on the street graph.

        Args:
            parent: NodePath the cat is attached to (normally `render`).
            coat: one of the dictionaries in CAT_COATS describing the colours
                and pattern of the fur and the eye colour.
            graph: the adjacency dictionary returned by `build_graph()`; the
                cat walks from node to node along it exactly like the bears.
        """
        self.coat = coat
        self.coat_name = coat["name"]
        self.root = parent.attachNewNode("cat")
        self.bear = self                       # lets generic code use `n.bear.root`
        self.role, self.name = "cat", random.choice(CAT_NAMES)
        self.visits, self.freeze = 0, False
        self.model = self.root.attachNewNode("catmodel")
        self.model.setScale(CAT_SCALE)
        self.seed = random.uniform(0, 100)     # desynchronises idle animations
        self.tail_side = random.choice((-1, 1))  # which way the tail curls when sitting
        self.talking, self.eyes = False, []
        self.collar = random.choice([None, None, (0.85, 0.15, 0.2), (0.15, 0.4, 0.85), (0.2, 0.7, 0.35), (0.9, 0.7, 0.1)])
        self._build(coat)

        self.graph = graph
        self.node = random.choice(list(graph))
        self.prev = None
        self.state, self.timer = "walk", 0.0
        self.sit_amt, self.alert_amt = 0.0, 0.0   # smooth blends between poses
        self.phase = random.uniform(0, 6.28)       # walking-cycle phase
        self.speed = random.uniform(0.9, 1.4)      # walking speed in m/s
        self.shy = random.uniform(1.0, 2.0)        # distance at which it bolts
        self.last_pp = None                        # previous player position
        self.root.setPos(self.node[0] + random.uniform(-1.5, 1.5), self.node[1] + random.uniform(-1.5, 1.5), GZ)
        self.pick_next()

    # ---- model ----------------------------------------------------------
    def _build(self, coat):
        """Construct every part of the cat's body from primitive shapes.

        The model hierarchy is
            model -> pose -> body -> { torso, 4 leg pivots, head, tail }
        `pose` is a pivot near the haunches: rotating it pitches the whole
        animal up into a sitting posture.  Parts that never move relative to
        each other (the torso ellipsoids, the pieces of a leg, the pieces of
        the head) are grouped and flattened into a single mesh to keep the
        number of draw calls low; parts that animate (leg pivots, ears, tail
        segments) stay separate nodes.

        Args:
            coat: the colour/pattern dictionary (see CAT_COATS).  Optional
                keys (paw, muzzle, chest, ear, leg, tail, tip, mask, nose,
                accent, accent2) override the automatically derived colours.
        """
        base, pat = coat["base"], coat["pattern"]
        acc, acc2 = coat.get("accent"), coat.get("accent2")
        fluff = coat.get("fluff", {"white": 1.7, "grey tabby": 1.4, "siamese": 1.3,
                                   "blue-grey": 1.3, "black": 0.8}.get(coat["name"], 1.0))

        def light(c, t):
            """Return colour `c` blended towards white by factor `t`."""
            return mix(c, (1, 1, 1), t)

        paw = coat.get("paw", light(base, 0.18))
        muzzle = coat.get("muzzle", light(base, 0.4))
        chest = coat.get("chest", light(base, 0.15))
        ear = coat.get("ear", base)
        legc = coat.get("leg", base)
        tailc = coat.get("tail", base)
        tipc = coat.get("tip", tailc)
        nose = coat.get("nose", (0.85, 0.55, 0.58))
        dark, pink, white = (0.05, 0.04, 0.04), (0.95, 0.65, 0.7), (0.98, 0.98, 0.98)
        eyec = coat["eyes"]

        self.pose = self.model.attachNewNode("pose")
        self.pose.setPos(0, -0.15, 0.1)                 # pivot near the haunches
        body = self.body = self.pose.attachNewNode("body")
        body.setPos(0, 0.15, -0.1)                      # keeps authored coordinates intact

        # --- torso: smooth spine core blended with chest, rump, shoulders, hips; combed fur tufts ---
        torso = body.attachNewNode("torso")
        prim(torso, "barrel", base, (0, -0.24, 0.272), (0.072, 0.082, 0.46), (0, -90, 0))
        for cy, cz, rx, ry, rz in TORSO:
            prim(torso, "sphere", base, (0, cy, cz), (rx, ry, rz))
            scatter_tufts(torso, base, (0, cy, cz), (rx, ry, rz), int(26 * fluff), 0.03 * fluff ** 0.5, 0.0075,
                          keep=lambda u: u[2] > -0.35, comb=(0, -0.7, -0.15))             # fur combed backwards
        prim(torso, "limb", base, (0, 0.17, 0.265), (0.056, 0.052, 0.12), (0, -28, 0))     # tapering neck
        scatter_tufts(torso, base, (0, 0.2, 0.31), (0.055, 0.065, 0.065), int(18 * fluff), 0.035, 0.008,
                      comb=(0, -0.3, 0.0))                                                  # neck ruff
        prim(torso, "sphere", chest, (0, 0.17, 0.25), (0.06, 0.08, 0.06))                  # chest / bib
        scatter_tufts(torso, chest, (0, 0.17, 0.25), (0.06, 0.08, 0.06), int(18 * fluff), 0.035, 0.008,
                      keep=lambda u: u[1] > 0, comb=(0, 0.2, -0.4))                         # chest fluff
        prim(torso, "sphere", chest, (0, -0.01, 0.205), (0.05, 0.17, 0.04))                # soft belly
        for s in (-1, 1):
            prim(torso, "sphere", base, (s * 0.058, 0.12, 0.255), (0.04, 0.06, 0.07))      # shoulder blades
            prim(torso, "pear", base, (s * 0.062, -0.13, 0.25), (0.05, 0.075, 0.08), (0, 0, 180))  # hip muscle
        if pat == "tabby":                                # stripes wrapping the body + chest bars
            for k in range(8):
                y = -0.2 + k * 0.055
                cz, rx, rz = torso_profile(y)
                prim(torso, "sphere", acc, (0, y, cz), (rx + 0.004, 0.007, rz + 0.004))
            for k in range(3):
                prim(torso, "sphere", acc, (0, 0.2 - k * 0.014, 0.205 + k * 0.0), (0.05, 0.005, 0.012 + 0.0))
        elif pat == "calico":                             # irregular orange/black patches
            for k in range(8):
                y = random.uniform(-0.2, 0.18)
                ang = random.uniform(-1.4, 1.4)
                cz, rx, rz = torso_profile(y)
                r = random.uniform(0.035, 0.055)
                prim(torso, "sphere", acc if k % 2 == 0 else acc2,
                     (math.sin(ang) * rx * 0.95, y, cz + math.cos(ang) * rz * 0.95), (r, r * 1.2, r * 0.9))
        if self.collar:                                   # collar with a golden bell and a name tag
            prim(torso, "torus", self.collar, (0, 0.205, 0.318), (0.058, 0.058, 0.058), (0, -28, 0))
            prim(torso, "sphere", GOLD, (0, 0.262, 0.286), (0.014, 0.014, 0.014))
            prim(torso, "box", dark, (0, 0.274, 0.286), (0.012, 0.003, 0.002))
            prim(torso, "sphere", self.collar, (0.02, 0.258, 0.284), (0.01, 0.003, 0.012))
        torso.flattenStrong()

        # --- legs: pivots at shoulder / hip so they can swing ---
        def make_leg(front, s):
            """Build one leg on a pivot; `front` selects fore/hind, `s` is -1 (left) or +1 (right)."""
            piv = body.attachNewNode("leg")
            piv.setPos(s * (0.05 if front else 0.056), 0.13 if front else -0.13, 0.24)
            g = piv.attachNewNode("parts")
            if front:   # straight column: elbow bump, tapering forearm, rounded paw
                prim(g, "sphere", base, (0, -0.01, -0.05), (0.036, 0.045, 0.06))
                prim(g, "limb", legc, (0, 0.004, -0.225), (0.03, 0.03, 0.2))
                prim(g, "pear", paw, (0, 0.014, -0.215), (0.028, 0.038, 0.024))
                scatter_tufts(g, legc, (0, 0, -0.06), (0.036, 0.045, 0.06), int(7 * fluff), 0.025, 0.006,
                              comb=(0, -0.5, -0.3))                                         # elbow fur
                bands = (-0.1, -0.15)
            else:       # Z shape: thigh -> angled shin -> vertical hock -> forward paw
                prim(g, "pear", base, (0, -0.005, -0.05), (0.052, 0.075, 0.09), (0, 0, 180))
                prim(g, "limb", legc, (0, -0.068, -0.185), (0.026, 0.027, 0.115), (0, -30, 0))
                prim(g, "barrel", legc, (0, -0.068, -0.235), (0.018, 0.02, 0.07))
                prim(g, "pear", paw, (0, -0.052, -0.215), (0.027, 0.045, 0.024))
                scatter_tufts(g, base, (0, -0.005, -0.05), (0.052, 0.075, 0.09), int(12 * fluff), 0.03, 0.007,
                              keep=lambda u: u[1] < 0.2, comb=(0, -0.5, -0.4))             # fluffy "trousers"
                bands = (-0.16, -0.2)
            toe_y = 0.05 if front else -0.01
            toe_z = -0.228 if front else -0.226
            for tx in (-0.011, 0.0, 0.011):               # three visible toes with tiny claw tips
                prim(g, "sphere", paw, (tx, toe_y + (0.004 if tx == 0 else 0), toe_z), (0.01, 0.012, 0.009))
                prim(g, "tuft", (0.92, 0.9, 0.85), (tx, toe_y + 0.012 + (0.004 if tx == 0 else 0), toe_z - 0.002),
                     (0.0022, 0.007, 0.0022), (0, -25, 0))
            if pat == "tabby":
                by = 0.004 if front else -0.068
                for bz in bands:
                    prim(g, "sphere", acc, (0, by, bz), (0.024, 0.026, 0.006))
            g.flattenStrong()
            return piv

        self.fl, self.fr = make_leg(True, -1), make_leg(True, 1)
        self.hl, self.hr = make_leg(False, -1), make_leg(False, 1)

        # --- head: pear-shaped skull, cheek ruff, muzzle with whisker dots, nose, Y-shaped mouth, whiskers ---
        head = self.head = body.attachNewNode("head")
        head.setPos(0, 0.27, 0.35)
        hg = head.attachNewNode("parts")
        prim(hg, "pear", base, (0, 0, 0), (0.062, 0.058, 0.052))                        # skull, wider at the cheeks
        prim(hg, "sphere", base, (0, 0.034, 0.03), (0.034, 0.03, 0.026))                # forehead / nose bridge
        for s in (-1, 1):
            prim(hg, "sphere", base, (s * 0.036, 0.018, -0.02), (0.03, 0.03, 0.028))    # cheek fur
            scatter_tufts(hg, base, (s * 0.036, 0.018, -0.02), (0.03, 0.03, 0.028), int(14 * fluff), 0.026, 0.006,
                          keep=lambda u, s=s: u[0] * s > 0.15, comb=(s * 0.4, -0.7, -0.2))  # cheek ruff
            prim(hg, "sphere", muzzle, (s * 0.014, 0.058, -0.016), (0.018, 0.016, 0.014))  # whisker pads
            for r_ in range(2):                                                         # whisker follicle dots
                for c_ in range(3):
                    prim(hg, "sphere", dark, (s * (0.014 + 0.006 * c_), 0.0715 - 0.003 * c_, -0.012 - 0.007 * r_ + 0.0),
                         (0.0017, 0.0017, 0.0017))
        prim(hg, "sphere", muzzle, (0, 0.056, -0.012), (0.024, 0.02, 0.018))            # muzzle bridge
        prim(hg, "sphere", muzzle, (0, 0.05, -0.036), (0.016, 0.016, 0.012))            # chin
        prim(hg, "ear", nose, (0, 0.0745, 0.0015), (0.011, 0.006, 0.009), (0, 0, 180))  # triangular nose, tip down
        prim(hg, "sphere", (1, 1, 1), (0.003, 0.0772, 0.0), (0.0025, 0.0012, 0.0015)).setLightOff()   # nose shine
        prim(hg, "box", dark, (0, 0.0735, -0.0125), (0.0025, 0.0025, 0.012))            # philtrum (the "Y" stem)
        for s in (-1, 1):
            prim(hg, "box", dark, (s * 0.008, 0.0715, -0.021), (0.016, 0.0025, 0.0025))  # mouth corners
            prim(hg, "sphere", muzzle, (s * 0.01, 0.062, -0.03), (0.011, 0.01, 0.007))   # lower lip
        if coat.get("mask"):                                                            # Siamese face mask
            prim(hg, "sphere", coat["mask"], (0, 0.035, -0.006), (0.04, 0.03, 0.036))
        if pat == "tabby":                                                              # forehead "M" + cheek lines
            for fx in (-0.014, 0.0, 0.014):
                prim(hg, "sphere", acc, (fx, 0.043, 0.04), (0.004, 0.004, 0.013))
            for s in (-1, 1):
                for k in range(2):
                    prim(hg, "sphere", acc, (s * 0.052, 0.022 + k * 0.01, -0.012 - k * 0.012), (0.012, 0.004, 0.004))
        elif pat == "calico":                                                           # a coloured patch over one eye
            prim(hg, "sphere", acc, (0.03, 0.02, 0.025), (0.034, 0.03, 0.03))
            prim(hg, "sphere", acc2, (-0.03, 0.01, 0.03), (0.032, 0.03, 0.028))
        for s in (-1, 1):                                                               # whiskers (tapering vibrissae)
            for k, th in enumerate((-26, -9, 9, 26)):
                dxw, dyw = s * math.cos(math.radians(th)), math.sin(math.radians(th))
                prim(hg, "tuft", white, (s * 0.02, 0.065, -0.014 + (k - 1.5) * 0.004), (0.0018, 0.085, 0.0018),
                     (math.degrees(math.atan2(-dxw, dyw)), -3 - k, 0))
            for k in range(2):                                                          # short brow whiskers
                prim(hg, "tuft", white, (s * 0.04, 0.05 + k * 0.004, 0.03 + k * 0.004), (0.0016, 0.045, 0.0016),
                     (-s * 55 + k * 12 * s, 10, 0))
        hg.flattenStrong()

        # --- eyes: separate pivots so they blink; layered iris, slit pupil, glints, tear duct ---
        self.eyes = []
        for s in (-1, 1):
            eye = head.attachNewNode("eye")
            eye.setPos(s * 0.028, 0.048, 0.012)
            eye.setH(-s * 18)                                                           # eyes angle outward
            eg = eye.attachNewNode("parts")
            prim(eg, "sphere", dark, (0, -0.001, 0), (0.0145, 0.0075, 0.0125))          # dark "eyeliner" lid rim
            prim(eg, "sphere", mix(eyec, (0, 0, 0), 0.35), (0, 0.0015, 0), (0.0128, 0.0075, 0.0108))   # outer iris ring
            prim(eg, "sphere", eyec, (0, 0.003, 0), (0.0105, 0.0072, 0.009))                           # iris
            prim(eg, "sphere", mix(eyec, (1, 1, 1), 0.35), (0, 0.0045, 0.0), (0.0055, 0.0065, 0.0055))  # bright inner ring
            prim(eg, "sphere", dark, (0, 0.0055, 0), (0.0033, 0.0072, 0.0092))                          # vertical slit pupil
            prim(eg, "sphere", white, (0.004, 0.0105, 0.004), (0.003, 0.003, 0.003)).setLightOff()      # main glint
            prim(eg, "sphere", white, (-0.003, 0.0098, -0.004), (0.0014, 0.0014, 0.0014)).setLightOff()  # small glint
            prim(eg, "sphere", pink, (-s * 0.0125, 0.003, -0.002), (0.0035, 0.003, 0.0035))             # tear duct
            eg.flattenStrong()
            self.eyes.append(eye)
        self.mouth = head.attachNewNode("mouth")                                        # opens when the cat meows
        self.mouth.setPos(0, 0.067, -0.026)
        mg = self.mouth.attachNewNode("parts")
        prim(mg, "sphere", (0.12, 0.03, 0.03), (0, 0, 0), (0.013, 0.012, 0.012))
        prim(mg, "sphere", (0.9, 0.45, 0.5), (0, 0.002, -0.006), (0.009, 0.01, 0.005))  # tongue
        for s in (-1, 1):
            prim(mg, "tuft", white, (s * 0.008, 0.004, 0.003), (0.0018, 0.008, 0.0018), (0, -90, 0))  # tiny fangs
        mg.flattenStrong()

        # --- ears: separate pivots so they can twitch; soft pointed shape, fluffy pink inside ---
        self.ears = []
        for s in (-1, 1):
            e = head.attachNewNode("ear")
            e.setPos(s * 0.042, -0.006, 0.042)
            e.setHpr(0, -8, s * 14)                                    # tilt slightly out and forward
            eg = e.attachNewNode("parts")
            prim(eg, "sphere", ear, (0, 0, 0.004), (0.03, 0.014, 0.014))                    # base blends into the skull
            prim(eg, "ear", ear, (0, 0, 0), (0.03, 0.011, 0.052))                           # outer ear
            prim(eg, "ear", pink if coat.get("ear") is None else dark, (0, 0.0065, 0.002), (0.019, 0.008, 0.036))
            for k in range(4):                                                              # inner-ear fur
                prim(eg, "tuft", light(base, 0.55), (s * 0.003 * (k % 2 * 2 - 1), 0.0095, 0.008 + 0.008 * k),
                     (0.003 * FUR_SCALE, 0.014 * FUR_SCALE, 0.003 * FUR_SCALE), (0, 55, 0))
            eg.flattenStrong()
            self.ears.append((e, s))

        # --- tail: nine tapering rounded tube segments with a fur brush ---
        self.tail = []
        parent = body.attachNewNode("tailroot")
        parent.setPos(0, -0.235, 0.285)
        for i in range(9):
            seg = parent.attachNewNode("seg%d" % i)
            if i > 0:
                seg.setPos(0, -0.032, 0)
            r = 0.02 - i * 0.0013
            col = tailc
            if i >= 7:
                col = tipc
            if pat == "calico":
                col = acc if i in (2, 3) else (acc2 if i in (5, 6) else tailc)
            prim(seg, "barrel", col, (0, 0, 0), (r, r, 0.038), (0, 90, 0))      # runs along -Y with rounded ends
            if pat == "tabby" and i % 2 == 1:
                prim(seg, "sphere", acc, (0, -0.018, 0), (r + 0.003, 0.006, r + 0.003))
            for k in range(int(3 * fluff)):                                    # fur brush around the tail
                a = k * 6.283 / max(1, int(3 * fluff)) + i * 0.9
                nx, nz = math.cos(a), math.sin(a)
                prim(seg, "tuft", col, (nx * r * 0.9, -0.018, nz * r * 0.9), (0.006 * FUR_SCALE, 0.03 * FUR_SCALE * fluff ** 0.5, 0.006 * FUR_SCALE),
                     (math.degrees(math.atan2(-nx, -0.5)), math.degrees(math.asin(nz * 0.7)), 0))
            self.tail.append(seg)
            parent = seg

    def _expression(self, t):
        """Animate the cat's face: blinking and meowing.

        * blink - every ~4.3 s (offset per cat by `seed`) the eyes squash shut for
          0.14 s; while the cat is relaxed and being petted (`alert_amt` high) the
          eyes stay half-closed in a content "slow blink";
        * meow - while `talking` is True the mouth opens and closes with an
          irregular rhythm, showing a pink tongue and little fangs; otherwise it
          stays shut.

        Args:
            t: absolute time in seconds (the game clock).
        """
        lid = 0.08 if (t + self.seed) % 4.3 < 0.14 else (0.45 if self.alert_amt > 0.5 else 1.0)
        for e in self.eyes:
            e.setSz(lid)
        opening = 0.25 + 0.75 * abs(math.sin(t * 9 + self.seed)) * abs(math.sin(t * 3.7)) if self.talking else 0.0
        self.mouth.setSz(0.03 + opening)

    # ---- animation ------------------------------------------------------
    def _pose(self, phase, amount, t):
        """Apply the current body pose, walking gait, head and ear motion.

        Everything is driven by two smoothed blend factors so transitions are
        never abrupt: `sit_amt` (0 = standing, 1 = sitting) and `alert_amt`
        (0 = relaxed, 1 = tail up / friendly).  Standing legs follow a
        diagonal walking gait (front-left moves with hind-right).  The sitting
        pose pitches the body up 45 degrees around the haunches, brings the
        forelegs vertical again and folds the hind legs forward.

        Args:
            phase: walking-cycle angle in radians (advanced by the caller).
            amount: gait strength, 0 = standing still, 1 = walking, ~1.4 = galloping.
            t: absolute time in seconds, used for idle looking/ear twitches.
        """
        sit = self.sit_amt
        swing = math.sin(phase) * 32 * amount * (1 - sit)
        self.pose.setP(45 * sit)
        self.pose.setR(math.sin(phase) * 2 * amount + (math.sin(t * 40) * 0.8 if self.alert_amt > 0.5 else 0))
        bob = abs(math.sin(phase)) * 0.006 * amount
        self.model.setZ((-0.13 * sit + bob) * CAT_SCALE)
        self.fl.setP(-45 * sit + swing)
        self.fr.setP(-45 * sit - swing)
        self.hl.setP(45 * sit - swing)
        self.hr.setP(45 * sit + swing)
        look = math.sin(t * 0.5 + self.seed) * 25 * sit
        self.head.setHpr(look, -30 * sit + math.sin(phase * 2) * 2 * amount, 0)
        twitch = max(0.0, math.sin(t * 1.3 + self.seed)) ** 15       # sharp, occasional flick
        for e, s in self.ears:
            e.setHpr(0, -8 + twitch * 15, s * (14 + twitch * 18 - 6 * amount))
        self._pose_tail(t, amount)
        self._expression(t)

    def _pose_tail(self, t, amount):
        """Bend and swish the nine tail segments for the current mood.

        Three base shapes are blended: a relaxed standing/walking curve, a
        sitting curve that lies along the ground and wraps sideways around the
        paws, and an "alert" curve in which the tail points straight up with a
        hooked tip.  A travelling sine wave adds a lazy swish that is stronger
        when sitting and subtle when walking.

        Args:
            t: absolute time in seconds (drives the swish).
            amount: gait strength, increases tail sway while moving.
        """
        stand = (-15, -12, -6, -2, 2, 4, 6, 6, 4)
        sit_p = (-30, -10, -5, 0, 0, 0, 0, 0, 0)
        up = (-22, -18, -14, -10, -6, -2, 4, 10, 12)
        for i, seg in enumerate(self.tail):
            p = stand[i] * (1 - self.sit_amt) + sit_p[i] * self.sit_amt
            p = p * (1 - self.alert_amt) + up[i] * self.alert_amt
            sway = math.sin(t * 1.6 + i * 0.55 + self.seed) * (3 + 9 * self.sit_amt + 3 * amount) * (i / 8.0)
            curl = self.tail_side * 14 * self.sit_amt * (1 if i > 0 else 0)
            seg.setHpr(sway + curl, p, 0)

    # ---- behaviour ------------------------------------------------------
    def pick_next(self, flee_from=None):
        """Choose the next street-graph node and a jittered target point.

        A relaxed cat picks a random neighbouring node and avoids turning
        straight back.  A fleeing cat looks at the current node, its neighbours
        and the node it came from, and picks whichever is farthest from the
        player, so it always runs away along a street instead of through
        buildings.  The target is jittered by up to 1.5 m so cats do not walk
        in a perfect line.

        Args:
            flee_from: the player's position (a Point3) when fleeing, else None.
        """
        if flee_from is not None:
            cands = [self.node] + list(self.graph[self.node]) + ([self.prev] if self.prev else [])
            best = max(cands, key=lambda n: (n[0] - flee_from.x) ** 2 + (n[1] - flee_from.y) ** 2)
            self.prev, self.node = self.node, best
        else:
            opts = [n for n in self.graph[self.node] if n != self.prev] or self.graph[self.node]
            self.prev = self.node
            self.node = random.choice(opts)
        self.target = Vec3(self.node[0] + random.uniform(-1.5, 1.5), self.node[1] + random.uniform(-1.5, 1.5), GZ)

    def _face(self, dx, dy, dt, rate):
        """Smoothly turn the whole cat towards the direction (dx, dy).

        Args:
            dx, dy: direction vector in world XY.
            dt: frame time in seconds.
            rate: turning speed; larger values turn faster (exponential smoothing).
        """
        want = math.degrees(math.atan2(-dx, dy))
        cur = self.root.getH()
        self.root.setH(cur + ((want - cur + 180) % 360 - 180) * min(1.0, dt * rate))

    def update(self, dt, t, pp):
        """Advance the cat by one frame (called every frame by the game).

        Order of work: estimate how fast the player is moving, handle the
        chatting state, decide whether the player scared the cat, run the
        current behaviour state, then blend poses and animate.

        Args:
            dt: seconds since the previous frame.
            t: absolute game time in seconds.
            pp: the player's current position (Point3).
        """
        rp = self.root.getPos()
        if self.last_pp is None:
            self.last_pp = Vec3(pp)
        pspeed = math.hypot(pp.x - self.last_pp.x, pp.y - self.last_pp.y) / max(dt, 1e-4)
        self.last_pp = Vec3(pp)
        dx, dy = pp.x - rp.x, pp.y - rp.y
        dist = math.hypot(dx, dy)
        near_z = abs(pp.z - rp.z) < 2.0
        self.talking = self.freeze                         # meow while being talked to

        if self.freeze:                                   # being talked to: sit, face player, tail up
            self._face(dx, dy, dt, 6)
            self.sit_amt += (1 - self.sit_amt) * min(1.0, dt * 4)
            self.alert_amt += (1 - self.alert_amt) * min(1.0, dt * 4)
            self._pose(self.phase, 0, t)
            return

        if self.state != "flee" and near_z and (dist < self.shy or (pspeed > 6 and dist < 3.5)):
            self.state = "flee"                           # the player startled the cat
            self.pick_next(pp)
        amount, speed = 0.0, 0.0
        if self.state in ("walk", "flee"):
            d = self.target - rp
            d.z = 0
            left = d.length()
            speed = 3.8 if self.state == "flee" else self.speed
            if left < 0.25:                               # arrived at the target
                if self.state == "flee" or random.random() < 0.35:
                    self.state = "walk"
                    self.pick_next()
                else:
                    self.state, self.timer = "sit", random.uniform(3, 9)
            else:
                d /= left
                self.root.setPos(rp + d * speed * dt)
                self._face(d.x, d.y, dt, 10)
                self.phase += dt * speed * 9
                amount = 1.4 if self.state == "flee" else 1.0
        elif self.state == "sit":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "walk"
                self.pick_next()
        goal_sit = 1.0 if self.state == "sit" else 0.0
        self.sit_amt += (goal_sit - self.sit_amt) * min(1.0, dt * 3)
        self.alert_amt += (0.0 - self.alert_amt) * min(1.0, dt * 3)
        self._pose(self.phase, amount, t)


# --------------------------------------------------------------------------
# Procedural textures
#
# No image files are needed: every texture is painted in code at start-up (128 x 128
# pixels, tileable).  They are grey-scale detail maps that *multiply* the object's own
# colour, so a "brick" texture on a reddish wall gives red bricks with lighter mortar.
# Texture coordinates are generated from world position (see `TeddyTown.tex`), which
# means any box can be textured without UV mapping and the pattern keeps a constant
# real-world size, however the box is scaled.
# --------------------------------------------------------------------------
def _hash2(i, j, seed=0):
    """Deterministic pseudo-random number in 0..1 for the integer pair (i, j).

    Used wherever a texture needs a repeatable random value per brick, plank,
    slab or pixel (the same inputs always give the same output, so textures
    are identical on every run).
    """
    return (math.sin(i * 12.9898 + j * 78.233 + seed * 37.719) * 43758.5453) % 1.0


def _lattice(seed, rows, cols=None):
    """Create a rows x cols grid of random numbers for `_vnoise` (cols defaults to rows)."""
    rnd = random.Random(seed)
    cols = cols or rows
    return [[rnd.random() for _ in range(cols)] for _ in range(rows)]


def _vnoise(grid, u, v):
    """Tileable smooth value noise at texture position (u, v), both in 0..1.

    The grid wraps around at its edges, so the noise (and therefore the texture
    built from it) tiles seamlessly.  Bilinear interpolation with a smooth-step
    easing keeps the result free of visible grid lines.

    Args:
        grid: lattice from `_lattice`; rows give the V frequency, columns the U frequency.
        u, v: position in the 0..1 tile.

    Returns:
        A value in 0..1.
    """
    rows, cols = len(grid), len(grid[0])
    x, y = u * cols, v * rows
    x0, y0 = int(math.floor(x)), int(math.floor(y))
    fx, fy = x - x0, y - y0
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    x0, y0 = x0 % cols, y0 % rows
    x1, y1 = (x0 + 1) % cols, (y0 + 1) % rows
    a = grid[y0][x0] * (1 - fx) + grid[y0][x1] * fx
    b = grid[y1][x0] * (1 - fx) + grid[y1][x1] * fx
    return a * (1 - fy) + b * fy


def _paint(name, size, fn):
    """Paint a texture by calling `fn(u, v) -> (r, g, b)` for every pixel.

    Args:
        name: texture name (for debugging).
        size: width and height in pixels.
        fn: function of the pixel's position in the 0..1 tile returning a grey/colour
            triple with components in 0..1.

    Returns:
        A Panda3D `Texture` with mip-mapping, or None if anything goes wrong (the
        game then simply renders that surface without a texture).
    """
    try:
        img = PNMImage(size, size, 3)
        for y in range(size):
            v = (y + 0.5) / size
            for x in range(size):
                r, g, b = fn((x + 0.5) / size, v)
                img.setXel(x, y, min(1.0, max(0.0, r)), min(1.0, max(0.0, g)), min(1.0, max(0.0, b)))
        tex = Texture(name)
        tex.load(img)
        try:
            tex.setMinfilter(Texture.FTLinearMipmapLinear)
            tex.setMagfilter(Texture.FTLinear)
            tex.setAnisotropicDegree(4)
        except Exception:
            pass
        return tex
    except Exception:
        return None


def build_textures(size=128):
    """Create the whole texture library used by the town.

    Textures (all tileable, grey-scale unless noted):
      * asphalt  - dark grain, bright aggregate stones, hairline cracks (8 m tile);
      * sidewalk - 4 x 4 concrete slabs with bevelled joints and slab-to-slab tint (2 m tile);
      * paving   - big stone blocks for the plaza and the Town Hall (3 m tile);
      * brick    - running-bond bricks with lighter mortar and per-brick variation (1.8 m tile);
      * siding   - horizontal clapboards with shadow lines and wood grain (1.6 m tile);
      * stucco   - fine plaster grain with faint blotches (2 m tile);
      * plaster  - interior wallpaper: soft vertical stripes (1.6 m tile);
      * wood     - plank floor with gaps, end joints and grain (1.2 m tile, planks along X);
      * grass    - mottled lawn with blade speckles (6 m tile);
      * shingle  - roof shingles in staggered rows (1.2 m tile);
      * water    - caustic-style ripple network that is scrolled to animate water.

    Args:
        size: pixel size of each square texture.

    Returns:
        dict name -> Texture (entries are missing if painting failed).
    """
    n32, n6, n16, n48, n24 = _lattice(1, 32), _lattice(2, 6), _lattice(3, 16), _lattice(4, 48), _lattice(5, 24)
    grain = _lattice(6, 36, 3)
    cracks = set()
    rnd = random.Random(5)
    for _ in range(3):
        x, y, a = rnd.randrange(size), rnd.randrange(size), rnd.uniform(0, 6.28)
        for _k in range(70):
            a += rnd.uniform(-0.5, 0.5)
            x += math.cos(a)
            y += math.sin(a)
            cracks.add((int(x) % size, int(y) % size))

    def asphalt(u, v):
        """Dark road surface: grain, bright aggregate flecks and a few hairline cracks."""
        i, j = int(u * size), int(v * size)
        n = 0.74 + 0.14 * _vnoise(n32, u, v) + 0.09 * _vnoise(n6, u, v)
        if _hash2(i, j) > 0.965:
            n += 0.15
        if (i, j) in cracks:
            n = 0.35
        return n, n, n * 1.02

    def sidewalk(u, v):
        """Concrete paving slabs (4 x 4 per tile) with dark joints and slight slab-to-slab tint."""
        su, sv = (u * 4) % 1, (v * 4) % 1
        n = 0.84 + 0.1 * _hash2(int(u * 4), int(v * 4)) + 0.06 * (_vnoise(n16, u, v) - 0.5)
        e = min(su, 1 - su, sv, 1 - sv)
        n *= 0.55 if e < 0.025 else (0.9 if e < 0.055 else 1.0)
        return n, n, n * 0.99

    def paving(u, v):
        """Large square stone blocks (6 x 6 per tile) with weathered, uneven tone."""
        su, sv = (u * 6) % 1, (v * 6) % 1
        n = 0.8 + 0.14 * _hash2(int(u * 6), int(v * 6), 3) + 0.08 * (_vnoise(n24, u, v) - 0.5)
        e = min(su, 1 - su, sv, 1 - sv)
        n *= 0.55 if e < 0.03 else (0.88 if e < 0.07 else 1.0)
        return n, n, n

    def brick(u, v):
        """Running-bond brick wall: 10 courses x 3 bricks, mortar lines lighter than the bricks."""
        rows, cols = 10, 3
        r = v * rows
        ri = int(r)
        ry = r - ri
        cc = u * cols + (0.5 if ri % 2 else 0.0)
        ci = int(cc)
        cx = cc - ci
        if ry < 0.1 or cx < 0.03:
            n = 0.97 - 0.04 * _vnoise(n32, u, v)
            return n, n, n
        n = 0.7 + 0.15 * _hash2(ci % cols, ri, 7) + 0.07 * _vnoise(n32, u, v) + 0.04 * (1 - ry)
        return n, n, n

    def siding(u, v):
        """Horizontal clapboards: a shadow line under each board, soft bevel and wood grain."""
        rows = 8
        r = v * rows
        ri = int(r)
        ry = r - ri
        n = 0.8 + 0.18 * ry + 0.05 * (_hash2(ri, 1) - 0.5) + 0.06 * (_vnoise(grain, u, v) - 0.5)
        if ry < 0.07:
            n *= 0.62
        return n, n, n

    def stucco(u, v):
        """Fine plaster / stucco: very small grain with gentle large blotches."""
        n = 0.88 + 0.09 * _vnoise(n48, u, v) + 0.05 * _vnoise(n6, u, v) + 0.03 * _hash2(int(u * size), int(v * size), 2)
        return n, n, n

    def plaster(u, v):
        """Interior wallpaper: soft vertical stripes (8 per tile) over a faint plaster grain."""
        stripe = 0.5 + 0.5 * math.sin(2 * math.pi * u * 8)
        n = 0.93 + 0.045 * stripe + 0.03 * (_vnoise(n24, u, v) - 0.5)
        return n, n, n

    def wood(u, v):
        """Plank floor: 6 planks across, each with its own tint, grain, gaps and end joints."""
        pv = v * 6
        pi = int(pv)
        py = pv - pi
        ju = (u + _hash2(pi, 9)) % 1.0
        n = (0.78 + 0.16 * _hash2(pi, 3)) * (0.9 + 0.18 * _vnoise(grain, u, v))
        if py < 0.045 or py > 0.955 or ju < 0.01:
            n = 0.42
        return n, n * 0.98, n * 0.95

    def grass(u, v):
        """Mottled lawn with darker and lighter blade speckles."""
        n = 0.8 + 0.12 * _vnoise(n16, u, v) + 0.07 * _vnoise(n48, u, v)
        h = _hash2(int(u * size), int(v * size), 4)
        if h > 0.92:
            n *= 1.12
        elif h < 0.08:
            n *= 0.85
        return n * 0.97, n, n * 0.93

    def shingle(u, v):
        """Roof shingles: 8 staggered rows, shadowed lower edges and tint per shingle."""
        rows, cols = 8, 6
        r = v * rows
        ri = int(r)
        ry = r - ri
        cc = u * cols + (0.5 if ri % 2 else 0.0)
        ci = int(cc)
        cx = cc - ci
        n = 0.74 + 0.2 * _hash2(ci % cols, ri, 5)
        n *= 0.62 + 0.38 * (1 - ry) ** 0.5
        if cx < 0.04:
            n *= 0.6
        return n, n, n

    def water(u, v):
        """Water caustics: bright, wavy network lines produced by three crossing sine waves."""
        a = math.sin(2 * math.pi * (2 * u + 3 * v))
        b = math.sin(2 * math.pi * (4 * u - v) + 1.3)
        c = math.sin(2 * math.pi * (u + 5 * v) + 2.1)
        t = (a + b + c) / 3.0
        n = 0.68 + 0.32 * (1 - abs(t)) ** 3
        return n * 0.95, n, n

    lib = {}
    for name, fn in (("asphalt", asphalt), ("sidewalk", sidewalk), ("paving", paving), ("brick", brick),
                     ("siding", siding), ("stucco", stucco), ("plaster", plaster), ("wood", wood),
                     ("grass", grass), ("shingle", shingle), ("water", water)):
        tx = _paint(name, size, fn)
        if tx is not None:
            lib[name] = tx
    return lib


# --------------------------------------------------------------------------
# Automatic sliding door
# --------------------------------------------------------------------------
class Door:
    """Automatic sliding double door.

    Two leaves sit in the doorway of a building's front wall.  When any bear
    (including the player) comes within about 2.8 m the leaves slide sideways
    into the wall pockets, and when everybody leaves they slide closed again.
    The doorway itself is always open for collision purposes, which is safe
    because the door is open whenever someone is close enough to walk through.
    """
    def __init__(self, game, cx, y, f, width, height, color):
        """Create the two door leaves.

        Args:
            game: the TeddyTown instance (the leaves are attached to its `render`).
            cx: world X of the door centre.
            y: world Y of the wall plane the door slides in.
            f: +1 or -1, the side of the building that faces the street; used to put
                the handles on the outside.
            width: total width of the doorway; each leaf is half of it.
            height: height of the doorway.
            color: (r, g, b) colour of the door leaves.
        """
        self.x, self.y, self.width, self.open = cx, y, width, 0.0
        self.leaves = []
        for s in (-1, 1):
            base = cx + s * width / 4
            leaf = game.render.attachNewNode("leaf")
            leaf.setPos(base, y, 0)
            prim(leaf, "box", color, (0, 0, height / 2), (width / 2 - 0.02, 0.12, height))
            glass = prim(leaf, "box", (0.7, 0.88, 1.0), (0, 0, height * 0.65), (width / 2 * 0.6, 0.14, height * 0.35))
            glassify(glass, 0.6)
            prim(leaf, "sphere", GOLD, (-s * width / 4 * 0.8, f * 0.08, height * 0.42), (0.05, 0.05, 0.05))
            self.leaves.append((leaf, s, base))

    def update(self, dt, points):
        """Slide the door open or closed depending on who is nearby.

        Args:
            dt: seconds since the last frame; the door moves at 2.5 openings/second.
            points: iterable of positions (Point3) of everyone who can trigger the
                door - the player and the walking bears.
        """
        near = any((p.x - self.x) ** 2 + (p.y - self.y) ** 2 < 2.8 ** 2 for p in points)
        target = 1.0 if near else 0.0
        step = dt * 2.5
        if self.open < target:
            self.open = min(target, self.open + step)
        elif self.open > target:
            self.open = max(target, self.open - step)
        for leaf, s, base in self.leaves:
            leaf.setX(base + s * self.open * self.width / 2)


# Per-building styling used by `building_details` / `interior_details` (keys are the sign names;
# houses use "HOUSE").  Missing keys fall back to sensible defaults.
BUILDING_DETAILS = {
    "LIBRARY": dict(style="brick", shutters=True, clock=2.9, icon="book", beams=True),
    "GENERAL STORE": dict(style="brick", clock=2.7, icon="apple", beams=True),
    "CAFE": dict(style="brick", shutters=True, wainscot=(0.42, 0.27, 0.17), clock=2.5, icon="cup", smoke="vent"),
    "POST OFFICE": dict(style="brick", wainscot=(0.3, 0.34, 0.45), clock=2.5, icon="letter"),
    "TOWN HALL": dict(style="brick", wainscot=(0.35, 0.25, 0.15), clock=3.8),
    "HOUSE": dict(style="siding", shutters=True, smoke="chimney", beams=True),
}
CURTAINS = [(0.75, 0.2, 0.25), (0.25, 0.45, 0.7), (0.85, 0.7, 0.3), (0.3, 0.6, 0.4), (0.7, 0.4, 0.65)]


class Smoke:
    """A column of soft smoke / steam puffs rising from a chimney or vent.

    A handful of translucent grey-white spheres loop upwards.  Each puff starts
    small and opaque, drifts sideways with a gentle wobble, grows and fades out
    as it rises, then restarts at the bottom.  Because every puff's position,
    size and opacity is a pure function of time there is no per-puff state.
    """

    def __init__(self, parent, pos, drift=(0.6, 0.25), rise=3.0, size=0.13, rate=0.2, count=7,
                 tint=(0.9, 0.9, 0.92)):
        """Create the puffs.

        Args:
            parent: node that receives the puffs (not a flattened node, they move).
            pos: (x, y, z) of the chimney opening.
            drift: (dx, dy) how far the wind pushes the smoke over a full life.
            rise: how high a puff climbs before it disappears.
            size: starting radius of a puff.
            rate: life cycles per second (higher = faster smoke).
            count: number of puffs.
            tint: (r, g, b) colour of the smoke.
        """
        self.pos, self.drift, self.rise, self.size, self.rate = pos, drift, rise, size, rate
        self.puffs = []
        for _ in range(count):
            n = prim(parent, "sphere_lo", tint, pos, (size, size, size))
            glassify(n, 0.5)
            n.setDepthWrite(False)
            n.setLightOff()
            self.puffs.append(n)

    def update(self, t):
        """Move, grow and fade every puff for time `t` (seconds)."""
        cnt = len(self.puffs)
        for i, n in enumerate(self.puffs):
            u = (t * self.rate + i / cnt) % 1.0
            sway = math.sin(t * 0.8 + i) * 0.12 * u
            n.setPos(self.pos[0] + self.drift[0] * u * u * 3 + sway, self.pos[1] + self.drift[1] * u * u * 3,
                     self.pos[2] + self.rise * u)
            sc = self.size * (0.5 + 2.6 * u)
            n.setScale(sc, sc, sc * 0.85)
            n.setColorScale(1, 1, 1, 0.55 * (1 - u) ** 1.3)


class Bird:
    """A small bird (gull or crow) circling high above the town with flapping wings."""

    def __init__(self, parent, center, radius, height, speed, phase, color):
        """Build the bird and remember its flight circle.

        Args:
            parent: node the bird is attached to.
            center: (x, y) centre of its circular flight path.
            radius: radius of the circle in metres.
            height: average flying height.
            speed: angular speed in rad/s (negative = clockwise).
            phase: starting angle so birds are spread out.
            color: (r, g, b) plumage colour.
        """
        self.c, self.r, self.hgt, self.speed, self.phase = center, radius, height, speed, phase
        self.root = parent.attachNewNode("bird")
        prim(self.root, "sphere", color, (0, 0, 0), (0.11, 0.3, 0.1))                    # body
        prim(self.root, "sphere", color, (0, 0.3, 0.05), (0.07, 0.08, 0.07))             # head
        prim(self.root, "tuft", (0.95, 0.7, 0.2), (0, 0.37, 0.04), (0.02, 0.07, 0.02))   # beak
        prim(self.root, "box", color, (0, -0.36, 0.0), (0.12, 0.22, 0.015))               # tail
        self.wings = []
        for s in (-1, 1):
            piv = self.root.attachNewNode("wing")
            piv.setPos(s * 0.08, 0.05, 0.05)
            prim(piv, "box", mix(color, (1, 1, 1), 0.1), (s * 0.32, 0, 0), (0.64, 0.26, 0.012))
            self.wings.append((piv, s))

    def update(self, t):
        """Fly along the circle and flap: position, heading and wing angle for time `t`."""
        a = self.phase + self.speed * t
        self.root.setPos(self.c[0] + self.r * math.cos(a), self.c[1] + self.r * math.sin(a),
                         self.hgt + 1.2 * math.sin(0.6 * t + self.phase))
        self.root.setH(math.degrees(a) + (0 if self.speed > 0 else 180))
        flap = math.sin(t * 9 + self.phase) * 40
        for piv, s in self.wings:
            piv.setR(-s * flap)


class Butterfly:
    """A butterfly fluttering in a wobbling loop around a flower patch."""

    def __init__(self, parent, home, color):
        """Build the butterfly.

        Args:
            parent: node the butterfly is attached to.
            home: (x, y) point it flutters around.
            color: (r, g, b) main wing colour.
        """
        self.home, self.phase = home, random.uniform(0, 100)
        self.root = parent.attachNewNode("butterfly")
        prim(self.root, "sphere_lo", (0.15, 0.1, 0.08), (0, 0, 0), (0.012, 0.05, 0.012))
        self.wings = []
        for s in (-1, 1):
            piv = self.root.attachNewNode("w")
            piv.setPos(s * 0.01, 0, 0)
            prim(piv, "box", color, (s * 0.04, 0, 0), (0.08, 0.06, 0.004))
            prim(piv, "box", mix(color, (1, 1, 1), 0.5), (s * 0.05, -0.03, 0), (0.05, 0.03, 0.0045))
            self.wings.append((piv, s))

    def update(self, t):
        """Flutter: Lissajous-style path, heading along the motion, fast wing beats."""
        p = self.phase + t
        x = self.home[0] + 1.2 * math.sin(p * 0.5) + 0.5 * math.sin(p * 1.3)
        y = self.home[1] + 1.2 * math.cos(p * 0.43) + 0.5 * math.cos(p * 1.1)
        z = 0.7 + 0.35 * math.sin(p * 0.9) + 0.12 * math.sin(p * 7)
        old = self.root.getPos()
        self.root.setPos(x, y, z)
        dx, dy = x - old.x, y - old.y
        if dx * dx + dy * dy > 1e-8:
            self.root.setH(math.degrees(math.atan2(-dx, dy)))
        flap = math.sin(p * 28) * 55
        for piv, s in self.wings:
            piv.setR(-s * flap)


# --------------------------------------------------------------------------
# Children's jigsaw puzzles
#
# The library has four low puzzle tables.  Each launch of the game picks four
# random topics out of ten and a new random seed, so the pictures are never the
# same twice.  The pictures are painted at run time by a tiny software painter
# (`Canvas`) - no image files are needed.  When the bear walks up to a table the
# game switches to "jigsaw mode": the 3D world is dimmed, the cursor becomes a
# bear paw, and the pieces (cut with real knobs and blanks) are dragged with the
# left mouse button.  When a piece is dropped on its slot the paw presses it in.
# --------------------------------------------------------------------------
PUZZLE_GRIDS = [(3, 2), (3, 3), (4, 3), (4, 4)]        # columns x rows per station: 6, 9, 12 and 16 pieces


class Canvas:
    """A very small software painter that draws flat-colour cartoon pictures.

    The pixels are kept in plain Python lists, so the painter works without any
    image library.  All drawing functions take *normalised* coordinates: x and y
    both run from 0 to 1 (0,0 = top-left).  Because the canvas is wider than it is
    tall, sizes given as a "radius" are fractions of the canvas *height* and are
    multiplied by `self.k` (= height / width) when converted to horizontal
    extents, which keeps circles round.  Colours are (r, g, b) or (r, g, b, a)
    tuples with 0..1 components; shapes have soft one-pixel edges.
    """

    def __init__(self, w, h, alpha=False):
        """Create a blank canvas.

        Args:
            w, h: size in pixels.
            alpha: if True the canvas starts fully transparent and keeps an alpha
                channel (used for the paw cursor); otherwise it starts white.
        """
        self.w, self.h, self.alpha = w, h, alpha
        clear = (0.0, 0.0, 0.0, 0.0) if alpha else (1.0, 1.0, 1.0, 1.0)
        self.buf = [[clear] * w for _ in range(h)]
        self.k = h / float(w)

    def _put(self, x, y, col, cov=1.0):
        """Blend colour `col` into pixel (x, y) with coverage `cov` (0..1) using normal alpha compositing."""
        a = cov * (col[3] if len(col) > 3 else 1.0)
        row = self.buf[y]
        if a >= 0.999:
            row[x] = (col[0], col[1], col[2], 1.0)
            return
        if a <= 0.0:
            return
        p = row[x]
        k = p[3] * (1 - a)
        oa = a + k
        row[x] = ((col[0] * a + p[0] * k) / oa, (col[1] * a + p[1] * k) / oa, (col[2] * a + p[2] * k) / oa, oa)

    def gradient(self, c0, c1):
        """Fill the whole canvas with a vertical gradient from colour c0 (top) to c1 (bottom)."""
        for y in range(self.h):
            t = y / float(max(1, self.h - 1))
            c = (c0[0] + (c1[0] - c0[0]) * t, c0[1] + (c1[1] - c0[1]) * t, c0[2] + (c1[2] - c0[2]) * t, 1.0)
            self.buf[y] = [c] * self.w

    def rect(self, x0, y0, x1, y1, col):
        """Fill the rectangle with corners (x0, y0) and (x1, y1) with colour `col`."""
        xa, xb = max(0, int(x0 * self.w)), min(self.w, int(x1 * self.w))
        ya, yb = max(0, int(y0 * self.h)), min(self.h, int(y1 * self.h))
        solid = len(col) < 4 or col[3] >= 0.999
        c4 = (col[0], col[1], col[2], 1.0)
        for y in range(ya, yb):
            if solid:
                self.buf[y][xa:xb] = [c4] * max(0, xb - xa)
            else:
                for x in range(xa, xb):
                    self._put(x, y, col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        """Fill an ellipse.

        Args:
            cx, cy: centre; rx: horizontal radius (fraction of canvas width);
                ry: vertical radius (fraction of canvas height).
            col: fill colour; rot: rotation of the ellipse in radians.
        """
        px, py = cx * self.w, cy * self.h
        rxp, ryp = max(0.5, rx * self.w), max(0.5, ry * self.h)
        big = max(rxp, ryp) + 1
        x0, x1 = max(0, int(px - big)), min(self.w, int(px + big) + 1)
        y0, y1 = max(0, int(py - big)), min(self.h, int(py + big) + 1)
        co, si = math.cos(rot), math.sin(rot)
        mn = min(rxp, ryp)
        for y in range(y0, y1):
            dy = y + 0.5 - py
            for x in range(x0, x1):
                dx = x + 0.5 - px
                u = dx * co + dy * si
                v = -dx * si + dy * co
                d = (u / rxp) ** 2 + (v / ryp) ** 2
                if d >= 1.0:
                    continue
                self._put(x, y, col, min(1.0, (1 - math.sqrt(d)) * mn + 0.5))

    def circle(self, cx, cy, r, col):
        """Fill a circle of radius `r` (a fraction of the canvas height) centred at (cx, cy)."""
        self.ellipse(cx, cy, r * self.k, r, col)

    def _poly_px(self, pts, col):
        """Scan-line fill of a polygon given in pixel coordinates (even-odd rule)."""
        n = len(pts)
        ya = max(0, int(min(p[1] for p in pts)))
        yb = min(self.h - 1, int(max(p[1] for p in pts)))
        for y in range(ya, yb + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    xs.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for j in range(0, len(xs) - 1, 2):
                for x in range(max(0, int(xs[j] + 0.5)), min(self.w, int(xs[j + 1] + 0.5))):
                    self._put(x, y, col)

    def poly(self, pts, col):
        """Fill a polygon given as a list of normalised (x, y) points."""
        self._poly_px([(x * self.w, y * self.h) for x, y in pts], col)

    def line(self, p0, p1, width, col):
        """Draw a straight line of the given width (fraction of canvas height) from p0 to p1."""
        x0, y0, x1, y1 = p0[0] * self.w, p0[1] * self.h, p1[0] * self.w, p1[1] * self.h
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1.0
        hw = width * self.h / 2
        nx, ny = -dy / ln * hw, dx / ln * hw
        self._poly_px([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], col)

    def curve(self, pts, width, col):
        """Draw a thick poly-line through the points with round joints (stems, strings, seaweed)."""
        for a, b in zip(pts, pts[1:]):
            self.line(a, b, width, col)
        for p in pts:
            self.circle(p[0], p[1], width / 2, col)

    def star(self, cx, cy, r1, r2, n, col, rot=0.0):
        """Fill an n-pointed star with outer radius r1 and inner radius r2 (fractions of height)."""
        pts = []
        for i in range(2 * n):
            r = r1 if i % 2 == 0 else r2
            a = rot + math.pi * i / n - math.pi / 2
            pts.append((cx + r * self.k * math.cos(a), cy + r * math.sin(a)))
        self.poly(pts, col)

    def to_texture(self, name="canvas"):
        """Convert the painted pixels into a Panda3D texture (RGB, or RGBA if the canvas has alpha)."""
        img = PNMImage(self.w, self.h, 4 if self.alpha else 3)
        for y, row in enumerate(self.buf):
            for x, p in enumerate(row):
                img.setXel(x, y, p[0], p[1], p[2])
                if self.alpha:
                    img.setAlpha(x, y, p[3])
        tex = Texture(name)
        tex.load(img)
        tex.setWrapU(Texture.WMClamp)
        tex.setWrapV(Texture.WMClamp)
        tex.setMagfilter(Texture.FTLinear)
        tex.setMinfilter(Texture.FTLinear)
        return tex


def _sky(cv, top=(0.45, 0.75, 0.98), bottom=(0.85, 0.94, 1.0)):
    """Fill the canvas with a sky gradient."""
    cv.gradient(top, bottom)


def _cloud(cv, x, y, s):
    """Paint a fluffy white cloud made of four overlapping circles; s = size (fraction of height)."""
    for dx, dy, r in ((-1.2, 0.2, 0.7), (0, -0.2, 1.0), (1.2, 0.15, 0.75), (0.1, 0.35, 0.8)):
        cv.circle(x + dx * s * cv.k, y + dy * s, r * s, (1, 1, 1))


def _sun(cv, x, y, r, rng):
    """Paint a cheerful sun with a ring of rays."""
    n = 12
    for i in range(n):
        a = 2 * math.pi * i / n
        cv.line((x + r * 1.25 * cv.k * math.cos(a), y + r * 1.25 * math.sin(a)),
                (x + r * 1.9 * cv.k * math.cos(a), y + r * 1.9 * math.sin(a)), r * 0.28, (1.0, 0.85, 0.2))
    cv.circle(x, y, r, (1.0, 0.9, 0.25))
    cv.circle(x, y, r * 0.78, (1.0, 0.95, 0.5))


def paint_sea(cv, rng):
    """Topic "Under the Sea": blue water with light rays, seaweed, many colourful fish, bubbles, a turtle and a starfish."""
    k = cv.k
    cv.gradient((0.45, 0.82, 0.97), (0.04, 0.26, 0.58))
    for _ in range(3):
        x = rng.uniform(0.1, 0.9)
        cv.poly([(x - 0.03, 0), (x + 0.03, 0), (x + 0.15, 1), (x - 0.1, 1)], (1, 1, 1, 0.08))
    cv.ellipse(0.3, 1.0, 0.45, 0.16, (0.93, 0.84, 0.58))
    cv.ellipse(0.8, 1.02, 0.4, 0.14, (0.88, 0.78, 0.5))
    for i in range(rng.randint(5, 7)):
        x, hgt = rng.uniform(0.04, 0.96), rng.uniform(0.15, 0.35)
        cv.curve([(x + 0.025 * math.sin(j * 1.3 + i), 0.92 - hgt * j / 6.0) for j in range(7)], 0.035,
                 (0.12, rng.uniform(0.55, 0.75), 0.3))
    for _ in range(rng.randint(5, 7)):
        x, y, s, d = rng.uniform(0.12, 0.88), rng.uniform(0.12, 0.7), rng.uniform(0.045, 0.085), rng.choice((-1, 1))
        col = rng.choice([(0.98, 0.55, 0.15), (0.95, 0.3, 0.35), (1.0, 0.85, 0.2), (0.7, 0.4, 0.9), (0.3, 0.8, 0.5)])
        cv.poly([(x - d * s * 1.2 * k, y), (x - d * s * 2.5 * k, y - s * 0.9), (x - d * s * 2.5 * k, y + s * 0.9)], col)
        cv.ellipse(x, y, s * 1.6 * k, s, col)
        cv.ellipse(x - d * s * 0.2 * k, y + s * 0.25, s * 1.1 * k, s * 0.45, mix(col, (1, 1, 1), 0.35))
        cv.circle(x + d * s * 0.9 * k, y - s * 0.2, s * 0.26, (1, 1, 1))
        cv.circle(x + d * s * 0.95 * k, y - s * 0.2, s * 0.12, (0.05, 0.05, 0.1))
    for _ in range(11):
        x, y, r = rng.uniform(0.05, 0.95), rng.uniform(0.05, 0.8), rng.uniform(0.012, 0.035)
        cv.circle(x, y, r, (1, 1, 1, 0.45))
        cv.circle(x - r * 0.25 * k, y - r * 0.25, r * 0.35, (1, 1, 1, 0.7))
    tx = rng.uniform(0.25, 0.75)                                   # a friendly turtle on the sand
    cv.ellipse(tx + 0.1 * k, 0.86, 0.05 * k, 0.045, (0.4, 0.7, 0.3))
    cv.ellipse(tx, 0.84, 0.13 * k, 0.09, (0.2, 0.55, 0.3))
    cv.ellipse(tx, 0.82, 0.09 * k, 0.05, (0.35, 0.7, 0.4))
    for dx in (-0.08, 0.08):
        cv.ellipse(tx + dx * k, 0.92, 0.04 * k, 0.03, (0.4, 0.7, 0.3))
    cv.star(rng.uniform(0.05, 0.2), 0.93, 0.055, 0.025, 5, (0.98, 0.5, 0.2), rng.uniform(0, 1))


def paint_space(cv, rng):
    """Topic "Outer Space": a starry night with ringed planets, a cratered moon and a red rocket with flames."""
    k = cv.k
    cv.gradient((0.02, 0.02, 0.15), (0.28, 0.08, 0.42))
    for _ in range(70):
        cv.circle(rng.random(), rng.random(), rng.uniform(0.003, 0.009), (1, 1, rng.uniform(0.7, 1)))
    for _ in range(3):
        cv.star(rng.random(), rng.random() * 0.8, 0.03, 0.012, 4, (1, 0.95, 0.6))
    for i in range(rng.randint(2, 3)):
        x, y, r = rng.uniform(0.12, 0.88), rng.uniform(0.15, 0.55), rng.uniform(0.07, 0.15)
        col = rng.choice([(0.9, 0.4, 0.3), (0.3, 0.6, 0.9), (0.95, 0.75, 0.3), (0.6, 0.4, 0.8), (0.3, 0.8, 0.6)])
        if rng.random() < 0.7:
            cv.ellipse(x, y, r * k * 2.0, r * 0.45, mix(col, (1, 1, 1), 0.4), -0.35)
        cv.circle(x, y, r, col)
        cv.ellipse(x - r * 0.3 * k, y - r * 0.3, r * 0.45 * k, r * 0.25, mix(col, (1, 1, 1), 0.3), -0.5)
        cv.ellipse(x + r * 0.2 * k, y + r * 0.4, r * 0.6 * k, r * 0.15, mix(col, (0, 0, 0), 0.25), 0.2)
    mx, my, mr = rng.uniform(0.7, 0.9), rng.uniform(0.12, 0.3), 0.09
    cv.circle(mx, my, mr, (0.9, 0.9, 0.85))
    for dx, dy, r in ((-0.03, -0.02, 0.02), (0.03, 0.03, 0.025), (0.0, -0.045, 0.012)):
        cv.circle(mx + dx * k * 2, my + dy * 1.4, r, (0.75, 0.75, 0.7))
    rx, ry = rng.uniform(0.3, 0.6), 0.62
    cv.poly([(rx - 0.03, ry + 0.2), (rx, ry + 0.34), (rx + 0.03, ry + 0.2)], (1.0, 0.6, 0.1))
    cv.poly([(rx - 0.015, ry + 0.2), (rx, ry + 0.28), (rx + 0.015, ry + 0.2)], (1.0, 0.9, 0.3))
    cv.poly([(rx - 0.05 * k * 2, ry + 0.02), (rx - 0.05 * k * 2, ry + 0.2), (rx - 0.09 * k * 2, ry + 0.22)], (0.85, 0.2, 0.2))
    cv.poly([(rx + 0.05 * k * 2, ry + 0.02), (rx + 0.05 * k * 2, ry + 0.2), (rx + 0.09 * k * 2, ry + 0.22)], (0.85, 0.2, 0.2))
    cv.ellipse(rx, ry + 0.08, 0.05 * k * 2, 0.14, (0.95, 0.95, 0.97))
    cv.poly([(rx - 0.05 * k * 2, ry - 0.02), (rx, ry - 0.14), (rx + 0.05 * k * 2, ry - 0.02)], (0.85, 0.2, 0.2))
    cv.circle(rx, ry + 0.05, 0.04, (0.3, 0.5, 0.8))
    cv.circle(rx, ry + 0.05, 0.028, (0.6, 0.85, 1.0))


def paint_farm(cv, rng):
    """Topic "Farm Friends": a sunny day with a red barn, fence, rolling hills and a spotted cow."""
    k = cv.k
    _sky(cv)
    _sun(cv, rng.uniform(0.78, 0.9), 0.15, 0.07, rng)
    for _ in range(3):
        _cloud(cv, rng.uniform(0.1, 0.65), rng.uniform(0.08, 0.28), rng.uniform(0.04, 0.06))
    cv.ellipse(0.3, 1.0, 0.7, 0.38, (0.45, 0.78, 0.32))
    cv.ellipse(0.85, 1.05, 0.6, 0.4, (0.32, 0.68, 0.26))
    bx = rng.uniform(0.06, 0.2)
    cv.rect(bx, 0.42, bx + 0.3, 0.74, (0.78, 0.16, 0.12))
    cv.poly([(bx - 0.02, 0.44), (bx + 0.15, 0.27), (bx + 0.32, 0.44)], (0.55, 0.1, 0.1))
    cv.rect(bx + 0.09, 0.52, bx + 0.21, 0.74, (0.96, 0.93, 0.85))
    cv.line((bx + 0.09, 0.52), (bx + 0.21, 0.74), 0.015, (0.78, 0.16, 0.12))
    cv.line((bx + 0.21, 0.52), (bx + 0.09, 0.74), 0.015, (0.78, 0.16, 0.12))
    cv.circle(bx + 0.15, 0.4, 0.03, (0.96, 0.93, 0.85))
    for i in range(14):
        cv.rect(0.02 + i * 0.075, 0.74, 0.04 + i * 0.075, 0.88, (0.62, 0.4, 0.2))
    cv.rect(0.0, 0.78, 1.0, 0.8, (0.7, 0.48, 0.25))
    cv.rect(0.0, 0.84, 1.0, 0.86, (0.7, 0.48, 0.25))
    cx, cy = rng.uniform(0.6, 0.78), 0.74
    for dx in (-0.09, -0.05, 0.05, 0.09):
        cv.rect(cx + dx * k * 2, cy + 0.05, cx + dx * k * 2 + 0.018, cy + 0.17, (0.95, 0.95, 0.95))
    cv.ellipse(cx, cy, 0.14 * k * 1.4, 0.1, (0.98, 0.98, 0.98))
    for dx, dy, r in ((-0.05, -0.02, 0.04), (0.03, 0.03, 0.035), (0.07, -0.04, 0.03)):
        cv.ellipse(cx + dx * k * 2, cy + dy, r * k * 1.6, r, (0.15, 0.15, 0.17))
    cv.ellipse(cx + 0.14 * k * 1.4, cy - 0.06, 0.06 * k, 0.065, (0.98, 0.98, 0.98))
    cv.ellipse(cx + 0.15 * k * 1.5, cy - 0.03, 0.04 * k, 0.035, (0.98, 0.7, 0.72))
    cv.circle(cx + 0.15 * k * 1.4, cy - 0.09, 0.011, (0.05, 0.05, 0.05))
    cv.ellipse(cx + 0.12 * k * 1.4, cy - 0.13, 0.02 * k, 0.03, (0.15, 0.15, 0.17), -0.4)


def paint_safari(cv, rng):
    """Topic "Safari Giraffe": golden savanna with acacia trees, a tall spotted giraffe and a hot-air balloon."""
    k = cv.k
    cv.gradient((1.0, 0.8, 0.45), (1.0, 0.93, 0.7))
    _sun(cv, rng.uniform(0.15, 0.3), 0.18, 0.08, rng)
    cv.rect(0, 0.76, 1, 1, (0.85, 0.7, 0.35))
    cv.ellipse(0.5, 0.78, 0.8, 0.06, (0.8, 0.65, 0.3))
    for tx in (rng.uniform(0.08, 0.22), rng.uniform(0.78, 0.92)):
        cv.poly([(tx - 0.012, 0.8), (tx + 0.012, 0.8), (tx + 0.006, 0.52), (tx - 0.006, 0.52)], (0.4, 0.28, 0.15))
        cv.ellipse(tx, 0.5, 0.11 * k * 1.7, 0.05, (0.3, 0.55, 0.22))
    bx, by = rng.uniform(0.62, 0.8), rng.uniform(0.18, 0.3)
    cv.ellipse(bx, by, 0.07 * k, 0.09, rng.choice([(0.9, 0.3, 0.3), (0.3, 0.6, 0.9), (0.9, 0.7, 0.2)]))
    for i in range(4):
        cv.ellipse(bx, by, (0.07 - i * 0.016) * k, 0.09, (1, 1, 1, 0.35 if i % 2 else 0.0))
    cv.line((bx - 0.03 * k, by + 0.08), (bx - 0.012, by + 0.15), 0.006, (0.3, 0.2, 0.1))
    cv.line((bx + 0.03 * k, by + 0.08), (bx + 0.012, by + 0.15), 0.006, (0.3, 0.2, 0.1))
    cv.rect(bx - 0.016, by + 0.15, bx + 0.016, by + 0.18, (0.5, 0.35, 0.2))
    gx = rng.uniform(0.35, 0.55)
    y_col, spot = (0.98, 0.8, 0.28), (0.65, 0.38, 0.12)
    for dx in (-0.08, -0.04, 0.05, 0.09):
        cv.rect(gx + dx * k * 2, 0.68, gx + dx * k * 2 + 0.02, 0.88, y_col)
    cv.ellipse(gx, 0.66, 0.15 * k * 1.3, 0.1, y_col)
    cv.poly([(gx + 0.06 * k * 2, 0.62), (gx + 0.12 * k * 2, 0.62), (gx + 0.115 * k * 2, 0.22), (gx + 0.075 * k * 2, 0.22)], y_col)
    cv.ellipse(gx + 0.11 * k * 2, 0.19, 0.07 * k * 1.3, 0.05, y_col)
    cv.ellipse(gx + 0.14 * k * 2, 0.205, 0.035 * k * 1.3, 0.03, (0.9, 0.65, 0.3))
    cv.circle(gx + 0.115 * k * 2, 0.175, 0.012, (0.05, 0.05, 0.05))
    for ex in (0.085, 0.125):
        cv.line((gx + ex * k * 2, 0.15), (gx + ex * k * 2, 0.1), 0.012, y_col)
        cv.circle(gx + ex * k * 2, 0.095, 0.014, spot)
    for dx, dy in ((-0.06, 0.64), (0.0, 0.68), (0.05, 0.63), (0.09, 0.5), (0.1, 0.38), (0.08, 0.28), (-0.1, 0.7)):
        cv.ellipse(gx + dx * k * 2, dy, 0.022 * k * 1.3, 0.03, spot)


def paint_garden(cv, rng):
    """Topic "Flower Garden": blue sky, green lawn, big flowers, butterflies and a ladybird."""
    k = cv.k
    _sky(cv, (0.55, 0.82, 1.0), (0.9, 0.97, 1.0))
    _sun(cv, rng.uniform(0.1, 0.9), 0.12, 0.06, rng)
    cv.ellipse(0.5, 1.15, 0.9, 0.5, (0.4, 0.75, 0.3))
    cv.ellipse(0.1, 0.85, 0.5, 0.2, (0.5, 0.82, 0.35))
    for i in range(rng.randint(5, 7)):
        x, y, r = rng.uniform(0.06, 0.94), rng.uniform(0.35, 0.65), rng.uniform(0.05, 0.085)
        pet = rng.choice([(0.95, 0.3, 0.4), (0.98, 0.8, 0.2), (0.7, 0.4, 0.9), (0.98, 0.55, 0.7), (1, 1, 1), (0.4, 0.6, 1.0)])
        cv.curve([(x, y + r), (x + 0.015 * math.sin(i), y + r + 0.15), (x, 1.0)], 0.018, (0.2, 0.6, 0.25))
        cv.ellipse(x + 0.04 * k, y + r + 0.12, 0.04 * k, 0.018, (0.25, 0.65, 0.3), 0.5)
        for j in range(6):
            a = j * math.pi / 3
            cv.circle(x + r * 0.9 * k * math.cos(a), y + r * 0.9 * math.sin(a), r * 0.6, pet)
        cv.circle(x, y, r * 0.5, (1.0, 0.85, 0.2))
        cv.circle(x - r * 0.12 * k, y - r * 0.12, r * 0.18, (1.0, 0.95, 0.6))
    for _ in range(rng.randint(2, 3)):
        bx, by, s = rng.uniform(0.1, 0.9), rng.uniform(0.1, 0.35), rng.uniform(0.04, 0.07)
        c1 = rng.choice([(0.98, 0.5, 0.15), (0.5, 0.5, 1.0), (0.95, 0.4, 0.7)])
        for sx in (-1, 1):
            cv.ellipse(bx + sx * s * 0.9 * k, by - s * 0.5, s * k * 1.1, s * 0.9, c1, -sx * 0.5)
            cv.ellipse(bx + sx * s * 0.7 * k, by + s * 0.6, s * k * 0.8, s * 0.65, mix(c1, (1, 1, 1), 0.3), sx * 0.5)
            cv.circle(bx + sx * s * 1.0 * k, by - s * 0.55, s * 0.25, (1, 1, 1))
        cv.ellipse(bx, by, s * 0.18 * k, s * 0.9, (0.2, 0.15, 0.1))
    lx, ly = rng.uniform(0.2, 0.8), 0.9
    cv.ellipse(lx, ly, 0.05 * k * 1.6, 0.045, (0.9, 0.15, 0.12))
    cv.circle(lx - 0.045 * k, ly - 0.01, 0.02, (0.1, 0.1, 0.1))
    cv.line((lx, ly - 0.045), (lx, ly + 0.045), 0.006, (0.1, 0.1, 0.1))
    for dx, dy in ((-0.02, -0.01), (0.02, 0.0), (-0.01, 0.025), (0.03, 0.025)):
        cv.circle(lx + dx * k * 1.6, ly + dy, 0.009, (0.1, 0.1, 0.1))


def paint_dino(cv, rng):
    """Topic "Dino Land": an erupting volcano, palm trees, eggs and a friendly long-necked dinosaur."""
    k = cv.k
    cv.gradient((1.0, 0.75, 0.5), (1.0, 0.92, 0.72))
    _sun(cv, rng.uniform(0.1, 0.3), 0.16, 0.07, rng)
    vx = rng.uniform(0.65, 0.8)
    cv.poly([(vx - 0.28 * k * 2, 0.8), (vx - 0.05 * k * 2, 0.28), (vx + 0.05 * k * 2, 0.28), (vx + 0.28 * k * 2, 0.8)], (0.5, 0.35, 0.3))
    cv.poly([(vx - 0.05 * k * 2, 0.28), (vx - 0.02 * k * 2, 0.4), (vx, 0.34), (vx + 0.03 * k * 2, 0.42), (vx + 0.05 * k * 2, 0.28)], (1.0, 0.4, 0.1))
    for i in range(4):
        cv.circle(vx + 0.02 * i * k, 0.22 - i * 0.05, 0.035 + i * 0.012, (0.55, 0.5, 0.5, 0.7))
    cv.rect(0, 0.78, 1, 1, (0.55, 0.78, 0.35))
    cv.ellipse(0.5, 0.8, 0.8, 0.05, (0.5, 0.72, 0.3))
    for tx in (rng.uniform(0.05, 0.15), rng.uniform(0.42, 0.5)):
        cv.curve([(tx, 0.82), (tx + 0.012, 0.6), (tx + 0.03, 0.45)], 0.028, (0.5, 0.33, 0.18))
        for a in (-2.6, -2.0, -1.2, -0.5, 0.3):
            cv.ellipse(tx + 0.03 + 0.05 * math.cos(a) * k * 2, 0.45 + 0.05 * math.sin(a), 0.06 * k * 2, 0.02, (0.2, 0.62, 0.25), a)
    dx0, col = rng.uniform(0.22, 0.4), rng.choice([(0.35, 0.72, 0.4), (0.4, 0.65, 0.85), (0.85, 0.55, 0.3)])
    for lx in (-0.07, 0.05):
        cv.ellipse(dx0 + lx * k * 2, 0.86, 0.035 * k * 1.4, 0.08, mix(col, (0, 0, 0), 0.15))
    cv.poly([(dx0 - 0.1 * k * 2, 0.72), (dx0 - 0.3 * k * 2, 0.82), (dx0 - 0.1 * k * 2, 0.8)], col)
    cv.ellipse(dx0, 0.72, 0.15 * k * 1.7, 0.1, col)
    cv.poly([(dx0 + 0.07 * k * 2, 0.7), (dx0 + 0.13 * k * 2, 0.7), (dx0 + 0.16 * k * 2, 0.35), (dx0 + 0.11 * k * 2, 0.35)], col)
    cv.ellipse(dx0 + 0.16 * k * 2, 0.33, 0.07 * k * 1.4, 0.05, col)
    cv.circle(dx0 + 0.185 * k * 2, 0.31, 0.011, (0.05, 0.05, 0.05))
    for i in range(5):
        cv.poly([(dx0 - 0.08 * k * 2 + i * 0.045 * k * 2, 0.64), (dx0 - 0.06 * k * 2 + i * 0.045 * k * 2, 0.57),
                 (dx0 - 0.04 * k * 2 + i * 0.045 * k * 2, 0.64)], (0.95, 0.55, 0.25))
    for ex in (0.65, 0.72):
        cv.ellipse(ex, 0.92, 0.035 * k * 1.3, 0.05, (0.97, 0.95, 0.85))
        cv.ellipse(ex, 0.92, 0.02 * k, 0.015, (0.55, 0.75, 0.4))


def paint_town(cv, rng):
    """Topic "Rainbow Town": a big rainbow over little coloured houses with trees and a sun."""
    k = cv.k
    _sky(cv)
    _sun(cv, rng.uniform(0.82, 0.92), 0.14, 0.06, rng)
    cols = [(0.9, 0.2, 0.2), (1.0, 0.6, 0.15), (1.0, 0.9, 0.2), (0.3, 0.75, 0.3), (0.3, 0.55, 0.95), (0.6, 0.35, 0.8)]
    for i, c in enumerate(cols):
        r = 0.55 - i * 0.04
        cv.ellipse(0.5, 0.85, r * 1.1, r, c)
    cv.ellipse(0.5, 0.85, 0.3 * 1.1, 0.3, (0.85, 0.94, 1.0))
    _cloud(cv, 0.12, 0.2, 0.05)
    _cloud(cv, 0.85, 0.32, 0.045)
    cv.rect(0, 0.82, 1, 1, (0.45, 0.76, 0.35))
    cv.rect(0, 0.93, 1, 1, (0.6, 0.6, 0.62))
    x = 0.03
    while x < 0.9:
        w, h = rng.uniform(0.12, 0.18), rng.uniform(0.14, 0.22)
        col = rng.choice([(0.95, 0.75, 0.75), (0.75, 0.85, 0.95), (0.98, 0.9, 0.6), (0.8, 0.95, 0.8), (0.9, 0.8, 0.95)])
        cv.rect(x, 0.82 - h, x + w, 0.82, col)
        cv.poly([(x - 0.01, 0.82 - h), (x + w / 2, 0.82 - h - 0.09), (x + w + 0.01, 0.82 - h)], rng.choice([(0.8, 0.25, 0.2), (0.45, 0.3, 0.2), (0.3, 0.4, 0.6)]))
        cv.rect(x + w * 0.4, 0.82 - h * 0.45, x + w * 0.6, 0.82, (0.5, 0.3, 0.15))
        for wx in (0.12, 0.62):
            cv.rect(x + w * wx, 0.82 - h * 0.85, x + w * (wx + 0.25), 0.82 - h * 0.58, (0.5, 0.8, 0.95))
        x += w + rng.uniform(0.02, 0.06)
        if rng.random() < 0.5 and x < 0.85:
            cv.rect(x, 0.7, x + 0.012, 0.82, (0.45, 0.3, 0.15))
            cv.circle(x + 0.006, 0.66, 0.05, (0.25, 0.65, 0.25))
            x += 0.06


def paint_train(cv, rng):
    """Topic "Choo-Choo Train": a steam engine pulling coloured wagons past green hills with puffs of smoke."""
    k = cv.k
    _sky(cv)
    _sun(cv, rng.uniform(0.1, 0.25), 0.13, 0.06, rng)
    cv.poly([(0, 0.7), (0.2, 0.35), (0.42, 0.7)], (0.55, 0.65, 0.75))
    cv.poly([(0.3, 0.7), (0.6, 0.28), (0.9, 0.7)], (0.48, 0.58, 0.7))
    cv.poly([(0.6, 0.28), (0.66, 0.38), (0.6, 0.35), (0.55, 0.4)], (1, 1, 1))
    cv.ellipse(0.25, 0.85, 0.6, 0.2, (0.45, 0.76, 0.32))
    cv.ellipse(0.85, 0.88, 0.5, 0.2, (0.38, 0.7, 0.28))
    cv.rect(0, 0.82, 1, 0.84, (0.35, 0.25, 0.2))
    cv.rect(0, 0.9, 1, 0.92, (0.35, 0.25, 0.2))
    for i in range(30):
        cv.rect(i * 0.036, 0.84, i * 0.036 + 0.02, 0.9, (0.5, 0.35, 0.2))
    ex = rng.uniform(0.05, 0.12)
    cv.rect(ex, 0.5, ex + 0.26, 0.76, (0.85, 0.15, 0.15))
    cv.rect(ex + 0.16, 0.36, ex + 0.26, 0.5, (0.95, 0.9, 0.8))
    cv.rect(ex + 0.15, 0.34, ex + 0.27, 0.37, (0.2, 0.2, 0.25))
    cv.rect(ex + 0.02, 0.38, ex + 0.07, 0.5, (0.15, 0.15, 0.2))
    cv.circle(ex + 0.045, 0.37, 0.025, (0.15, 0.15, 0.2))
    cv.rect(ex + 0.18, 0.4, ex + 0.24, 0.47, (0.55, 0.85, 1.0))
    cv.rect(ex + 0.0, 0.7, ex + 0.26, 0.76, (0.2, 0.2, 0.25))
    for i in range(3):
        cv.circle(ex + 0.05 + i * 0.075 * 1.3, 0.78, 0.055 if i == 2 else 0.04, (0.2, 0.2, 0.25))
        cv.circle(ex + 0.05 + i * 0.075 * 1.3, 0.78, 0.018, (0.8, 0.8, 0.85))
    for i in range(4):
        cv.circle(ex + 0.045 + 0.03 * i * k, 0.3 - i * 0.07, 0.035 + i * 0.012, (1, 1, 1, 0.8))
    wx = ex + 0.3
    for c in rng.sample([(0.3, 0.55, 0.95), (1.0, 0.8, 0.2), (0.3, 0.75, 0.4), (0.7, 0.4, 0.85)], 2):
        cv.rect(wx, 0.56, wx + 0.22, 0.76, c)
        cv.rect(wx + 0.02, 0.6, wx + 0.1, 0.68, (1, 1, 1, 0.6))
        cv.circle(wx + 0.05, 0.78, 0.035, (0.2, 0.2, 0.25))
        cv.circle(wx + 0.17, 0.78, 0.035, (0.2, 0.2, 0.25))
        cv.rect(wx - 0.04, 0.74, wx, 0.76, (0.2, 0.2, 0.25))
        wx += 0.26


def paint_party(cv, rng):
    """Topic "Birthday Party": a tall layered cake with candles, balloons, bunting and confetti."""
    k = cv.k
    cv.gradient((1.0, 0.9, 0.95), (0.98, 0.95, 0.85))
    for i in range(10):
        cv.poly([(i * 0.1, 0), (i * 0.1 + 0.1, 0), (i * 0.1 + 0.05, 0.1)], rng.choice(
            [(0.95, 0.3, 0.4), (0.3, 0.7, 0.95), (1.0, 0.85, 0.2), (0.4, 0.8, 0.4), (0.8, 0.5, 0.9)]))
    for _ in range(40):
        cv.ellipse(rng.random(), rng.uniform(0.12, 1.0), 0.008 * k, 0.012, rng.choice(
            [(0.95, 0.3, 0.4), (0.3, 0.7, 0.95), (1.0, 0.85, 0.2), (0.4, 0.8, 0.4)]), rng.uniform(0, 3))
    cv.ellipse(0.5, 0.93, 0.32, 0.04, (0.85, 0.85, 0.9))
    cx = rng.uniform(0.42, 0.58)
    for i, (w, c) in enumerate(((0.3, (0.95, 0.6, 0.75)), (0.22, (1.0, 0.85, 0.6)), (0.14, (0.75, 0.9, 1.0)))):
        y1 = 0.92 - i * 0.2
        cv.rect(cx - w / 2 * 1.2, y1 - 0.2, cx + w / 2 * 1.2, y1, c)
        cv.ellipse(cx, y1 - 0.2, w / 2 * 1.2, 0.03, (1, 1, 1))
        for j in range(5):
            cv.circle(cx - w / 2 * 1.2 + (j + 0.5) * w * 1.2 / 5, y1 - 0.2, 0.025, (1, 1, 1))
        for j in range(4):
            cv.circle(cx - w * 0.5 + j * w / 3.0, y1 - 0.08, 0.012, rng.choice([(0.9, 0.2, 0.3), (0.3, 0.6, 0.9)]))
    for j in (-1, 0, 1):
        cv.rect(cx + j * 0.03 - 0.006, 0.28, cx + j * 0.03 + 0.006, 0.36, rng.choice([(0.9, 0.3, 0.3), (0.3, 0.6, 0.9), (1, 0.8, 0.2)]))
        cv.ellipse(cx + j * 0.03, 0.265, 0.008 * k, 0.025, (1.0, 0.75, 0.15))
    for _ in range(rng.randint(4, 6)):
        bx, by, r = rng.choice((rng.uniform(0.05, 0.25), rng.uniform(0.75, 0.95))), rng.uniform(0.25, 0.55), rng.uniform(0.06, 0.09)
        c = rng.choice([(0.95, 0.3, 0.4), (0.3, 0.7, 0.95), (1.0, 0.85, 0.2), (0.4, 0.8, 0.4), (0.8, 0.5, 0.9)])
        cv.curve([(bx, by + r * 1.2), (bx + 0.02, by + r * 2.2), (bx - 0.015, by + r * 3.2)], 0.006, (0.4, 0.4, 0.45))
        cv.ellipse(bx, by, r * 0.8 * k, r * 1.1, c)
        cv.poly([(bx - 0.012 * k, by + r * 1.1), (bx + 0.012 * k, by + r * 1.1), (bx, by + r * 1.3)], mix(c, (0, 0, 0), 0.2))
        cv.ellipse(bx - r * 0.3 * k, by - r * 0.4, r * 0.18 * k, r * 0.3, (1, 1, 1, 0.55), 0.4)


def paint_picnic(cv, rng):
    """Topic "Teddy Picnic": a checked blanket with a basket, apples and a teddy bear sitting in the sun."""
    k = cv.k
    _sky(cv, (0.55, 0.82, 1.0), (0.85, 0.95, 1.0))
    _sun(cv, rng.uniform(0.8, 0.92), 0.14, 0.07, rng)
    _cloud(cv, 0.2, 0.15, 0.05)
    cv.ellipse(0.5, 0.95, 0.9, 0.5, (0.42, 0.76, 0.32))
    cv.poly([(0.12, 0.92), (0.88, 0.92), (0.78, 0.62), (0.22, 0.62)], (0.95, 0.95, 0.95))
    c1 = rng.choice([(0.9, 0.2, 0.25), (0.25, 0.5, 0.9), (0.95, 0.65, 0.15)])
    for i in range(8):
        for j in range(3):
            if (i + j) % 2 == 0:
                y0, y1 = 0.62 + j * 0.1, 0.62 + (j + 1) * 0.1
                xl0, xl1 = 0.22 - 0.1 * (j / 3.0), 0.22 - 0.1 * ((j + 1) / 3.0)
                xr0, xr1 = 0.78 + 0.1 * (j / 3.0), 0.78 + 0.1 * ((j + 1) / 3.0)
                cv.poly([(xl0 + (xr0 - xl0) * i / 8, y0), (xl0 + (xr0 - xl0) * (i + 1) / 8, y0),
                         (xl1 + (xr1 - xl1) * (i + 1) / 8, y1), (xl1 + (xr1 - xl1) * i / 8, y1)], c1)
    bx = 0.67
    cv.rect(bx, 0.7, bx + 0.16, 0.82, (0.75, 0.5, 0.25))
    cv.curve([(bx + 0.01, 0.7), (bx + 0.04, 0.6), (bx + 0.12, 0.6), (bx + 0.15, 0.7)], 0.015, (0.6, 0.4, 0.2))
    cv.line((bx, 0.74), (bx + 0.16, 0.74), 0.01, (0.6, 0.4, 0.2))
    for ax in (0.3, 0.4, 0.5):
        cv.circle(ax, 0.84, 0.035, (0.9, 0.15, 0.15))
        cv.ellipse(ax + 0.012, 0.8, 0.012 * k, 0.018, (0.25, 0.65, 0.25), 0.6)
        cv.circle(ax - 0.01 * k, 0.83, 0.01, (1, 0.6, 0.6, 0.7))
    tx, fur = rng.uniform(0.38, 0.5), rng.choice([(0.7, 0.48, 0.28), (0.85, 0.65, 0.4), (0.55, 0.38, 0.25)])
    cv.ellipse(tx, 0.68, 0.11 * k * 1.3, 0.14, fur)
    cv.ellipse(tx, 0.7, 0.07 * k * 1.3, 0.1, mix(fur, (1, 1, 0.9), 0.5))
    for s in (-1, 1):
        cv.ellipse(tx + s * 0.12 * k * 1.2, 0.75, 0.05 * k * 1.2, 0.04, fur)
        cv.ellipse(tx + s * 0.06 * k * 1.4, 0.8, 0.05 * k * 1.4, 0.04, fur)
        cv.circle(tx + s * 0.1 * k * 1.5, 0.44, 0.045, fur)
        cv.circle(tx + s * 0.1 * k * 1.5, 0.44, 0.025, (0.95, 0.65, 0.7))
    cv.circle(tx, 0.5, 0.115, fur)
    cv.ellipse(tx, 0.54, 0.06 * k * 1.3, 0.045, mix(fur, (1, 1, 0.9), 0.5))
    cv.ellipse(tx, 0.52, 0.02 * k * 1.3, 0.014, (0.15, 0.1, 0.1))
    for s in (-1, 1):
        cv.circle(tx + s * 0.04 * k * 1.5, 0.47, 0.014, (0.1, 0.07, 0.07))
    cv.ellipse(tx, 0.585, 0.025 * k * 1.3, 0.008, (0.3, 0.15, 0.15))


TOPICS = [("Under the Sea", paint_sea), ("Outer Space", paint_space), ("Farm Friends", paint_farm),
          ("Safari Giraffe", paint_safari), ("Flower Garden", paint_garden), ("Dino Land", paint_dino),
          ("Rainbow Town", paint_town), ("Choo-Choo Train", paint_train), ("Birthday Party", paint_party),
          ("Teddy Picnic", paint_picnic)]


def make_paw_texture(fur=(0.8, 0.58, 0.35)):
    """Paint the bear-paw cursor: a furry palm with four rounded fingers and dark pads.

    The paw is drawn on a transparent 128 x 128 canvas, fingers pointing up.
    A darker outline is painted first (slightly larger shapes) and the fur colour
    is painted on top, which gives a cartoon outline without any line drawing.

    Args:
        fur: (r, g, b) fur colour (the player's bear fur by default).

    Returns:
        A Panda3D texture with an alpha channel.
    """
    cv = Canvas(128, 128, alpha=True)
    edge = mix(fur, (0.1, 0.05, 0.02), 0.6)
    pad = (0.36, 0.2, 0.17)
    fingers = ((0.2, 0.37), (0.385, 0.22), (0.615, 0.22), (0.8, 0.37))
    cv.ellipse(0.5, 0.67, 0.35, 0.33, edge)
    for fx, fy in fingers:
        cv.circle(fx, fy, 0.15, edge)
    cv.ellipse(0.5, 0.67, 0.32, 0.3, fur)
    for fx, fy in fingers:
        cv.circle(fx, fy, 0.13, fur)
    cv.ellipse(0.5, 0.71, 0.19, 0.145, pad)
    cv.ellipse(0.46, 0.66, 0.06, 0.04, mix(pad, (1, 1, 1), 0.25))
    for fx, fy in fingers:
        cv.circle(fx, fy + 0.03, 0.06, pad)
        cv.circle(fx - 0.015, fy + 0.015, 0.02, mix(pad, (1, 1, 1), 0.25))
    return cv.to_texture("paw")


def knob_points(sign, rng):
    """Return the shape of one jigsaw edge as (s, n) pairs.

    `s` runs from 0 to 1 along the edge and `n` is the sideways bulge, both in
    units of the edge length.  The edge is straight, then narrows into a neck and
    swells into a round head (a classic jigsaw knob), then returns to the
    straight line.  Small random changes to the head size and position make
    every knob look hand-cut.

    Args:
        sign: +1 for a knob bulging to the positive side of the edge, -1 for a
            blank (the same curve on the other side).
        rng: `random.Random` instance used for the jitter.
    """
    cs = 0.5 + rng.uniform(-0.04, 0.04)
    r = 0.095 * rng.uniform(0.92, 1.1)
    c = (cs, 0.155 * rng.uniform(0.95, 1.1))
    pts = [(0.0, 0.0), (0.33, 0.0), (0.37, 0.02), (cs - 0.075, 0.075)]
    for k in range(15):
        a = math.radians(225 - 270 * k / 14.0)
        pts.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a)))
    pts += [(cs + 0.075, 0.075), (0.63, 0.02), (0.67, 0.0), (1.0, 0.0)]
    return [(s, n * sign) for s, n in pts]


def triangulate(poly):
    """Split a simple polygon into triangles by ear clipping.

    The jigsaw outlines are not convex (knobs and blanks), so they cannot be drawn
    as a simple triangle fan.  Ear clipping repeatedly cuts off a convex corner
    whose triangle contains no other vertex until only one triangle is left.

    Args:
        poly: list of (x, z) points, either orientation.

    Returns:
        List of (i, j, k) index triples into `poly`, all counter-clockwise.
    """
    n = len(poly)
    idx = list(range(n))
    area = sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n))
    if area < 0:
        idx.reverse()

    def cross(a, b, c):
        """2D cross product of (b - a) and (c - a): positive when a, b, c turn counter-clockwise."""
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    tris, guard = [], 0
    while len(idx) > 3 and guard < 20000:
        guard += 1
        m, clipped = len(idx), False
        for i in range(m):
            a, b, c = idx[i - 1], idx[i], idx[(i + 1) % m]
            pa, pb, pc = poly[a], poly[b], poly[c]
            if cross(pa, pb, pc) < -1e-12:
                continue
            if any(cross(pa, pb, poly[j]) >= -1e-9 and cross(pb, pc, poly[j]) >= -1e-9 and cross(pc, pa, poly[j]) >= -1e-9
                   for j in idx if j not in (a, b, c)):
                continue
            tris.append((a, b, c))
            idx.pop(i)
            clipped = True
            break
        if not clipped:
            break
    if len(idx) == 3:
        tris.append(tuple(idx))
    return tris


def point_in_poly(px, pz, poly):
    """Return True if the point (px, pz) is inside the polygon `poly` (even-odd ray casting)."""
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, zi = poly[i]
        xj, zj = poly[j]
        if (zi > pz) != (zj > pz) and px < (xj - xi) * (pz - zi) / (zj - zi) + xi:
            inside = not inside
        j = i
    return inside


def make_puzzle_outlines(cols, rows, pw, ph, rng):
    """Cut a pw*cols by ph*rows picture into jigsaw pieces and return their outlines.

    Every internal edge gets a random knob direction.  The same edge curve is
    shared by the two pieces that meet there (one sees a knob, the other the
    matching blank), so the pieces fit exactly.  Coordinates: the picture's
    top-left corner is (0, 0) and z grows downwards as negative numbers.

    Args:
        cols, rows: number of columns and rows.
        pw, ph: width and height of one cell.
        rng: `random.Random` used for knob direction and jitter.

    Returns:
        dict mapping (row, col) -> list of (x, z) outline points in picture
        coordinates.
    """
    horiz = {}       # edge between (r, c) and (r+1, c): runs left -> right, bulge sign +1 = upwards
    vert = {}        # edge between (r, c) and (r, c+1): runs top -> bottom, bulge sign +1 = to the right
    for r in range(rows - 1):
        for c in range(cols):
            x0, y = c * pw, -(r + 1) * ph
            kp = knob_points(rng.choice((-1, 1)), rng)
            horiz[(r, c)] = [(x0 + s * pw, y + n * pw) for s, n in kp]
    for r in range(rows):
        for c in range(cols - 1):
            x, y0 = (c + 1) * pw, -r * ph
            kp = knob_points(rng.choice((-1, 1)), rng)
            vert[(r, c)] = [(x + n * ph, y0 - s * ph) for s, n in kp]
    out = {}
    for r in range(rows):
        for c in range(cols):
            tl, tr = (c * pw, -r * ph), ((c + 1) * pw, -r * ph)
            br, bl = ((c + 1) * pw, -(r + 1) * ph), (c * pw, -(r + 1) * ph)
            top = horiz[(r - 1, c)] if r > 0 else [tl, tr]
            right = vert[(r, c)] if c < cols - 1 else [tr, br]
            bottom = list(reversed(horiz[(r, c)])) if r < rows - 1 else [br, bl]
            left = list(reversed(vert[(r, c - 1)])) if c > 0 else [bl, tl]
            out[(r, c)] = top[:-1] + right[:-1] + bottom[:-1] + left[:-1]
    return out


class PuzzleStation:
    """One jigsaw table in the library: its topic, picture seed, size and box-lid preview."""

    def __init__(self, topic, painter, seed, grid, pos, preview):
        """Store the station data.

        Args:
            topic: display name of the picture topic.
            painter: the function `paint_*(canvas, rng)` that draws this topic.
            seed: random seed of the picture (changes on every game start).
            grid: (columns, rows) of the puzzle.
            pos: (x, y, z) world position of the table centre (z = floor).
            preview: small texture shown on the box lid.
        """
        self.topic, self.painter, self.seed, self.grid, self.pos, self.preview = topic, painter, seed, grid, pos, preview
        self.armed, self.plays, self.done = True, 0, 0


class JigPiece:
    """One draggable puzzle piece: its outline, current position, target slot and scene nodes."""

    def __init__(self, r, c, poly, tx, tz):
        """Create the data of a piece (the scene nodes are attached later by `Jigsaw.build`).

        Args:
            r, c: row and column of the piece's slot.
            poly: outline relative to the piece centre.
            tx, tz: screen position of the slot centre (where the piece belongs).
        """
        self.r, self.c, self.poly, self.tx, self.tz = r, c, poly, tx, tz
        self.x = self.z = 0.0
        self.placed = False
        self.holder = self.shadow = None

    def move_to(self, x, z):
        """Move the piece centre to the screen position (x, z)."""
        self.x, self.z = x, z
        self.holder.setPos(x, 0, z)


class Jigsaw:
    """The jigsaw game mode: a 2D overlay with a paw cursor, draggable pieces and snapping.

    The controller owns everything shown in the mode: a dimming backdrop, a green
    felt board with a faint ghost picture and slot outlines (the "hint"), a wooden
    tray, the pieces, the bear-paw cursor with its forearm, a "ring" effect that
    appears when a piece is pressed in, confetti when the puzzle is finished, a
    title, a progress counter and two buttons (Hint, Leave).  The game calls
    `start(station)` when the bear reaches a table and `update` every frame; the
    left mouse button is forwarded to `mouse_down` / `mouse_up`.
    """

    def __init__(self, game):
        """Create the (hidden) overlay.

        Args:
            game: the `TeddyTown` instance (gives access to aspect2d, the mouse and the window).
        """
        self.g = game
        self.active = False
        self.station = None
        self.pieces, self.loose, self.held = [], [], None
        self.anim, self.complete, self.done_timer = None, False, 0.0
        self.hint_on, self.confetti, self.grab_amt = True, [], 0.0
        self.hint_nodes, self.ring = [], None
        self.off = (0.0, 0.0)
        self.paw_pos = (0.0, 0.0)
        self.root = game.aspect2d.attachNewNode("jigsaw")
        self.root.setBin("gui-popup", 0)
        self.root.hide()
        cm = CardMaker("dim")
        cm.setFrame(-4, 4, -2, 2)
        self.dim = self.root.attachNewNode(cm.generate())
        self.dim.setColor(0.02, 0.02, 0.05, 0.72)
        self.dim.setTransparency(TransparencyAttrib.MAlpha)
        self.felt = self.root.attachNewNode("felt")
        self.board_layer = self.root.attachNewNode("placed")
        self.loose_layer = self.root.attachNewNode("loose")
        self.fx_layer = self.root.attachNewNode("fx")
        self.ring_tex = None
        self.paw_tex = make_paw_texture()
        cm = CardMaker("arm")
        cm.setFrame(-0.11, 0.11, 0, 1)
        self.arm = self.root.attachNewNode(cm.generate())
        self.arm.setColor(0.72, 0.52, 0.3, 1)
        cm = CardMaker("paw")
        cm.setFrame(-0.16, 0.16, -0.16, 0.16)
        self.paw = self.root.attachNewNode(cm.generate())
        self.paw.setTexture(self.paw_tex)
        self.paw.setTransparency(TransparencyAttrib.MAlpha)
        self.title = OnscreenText(parent=self.root, text="", scale=0.085, fg=(1, 0.92, 0.6, 1), shadow=(0, 0, 0, 1),
                                  align=TextNode.ALeft, mayChange=True)
        self.info = OnscreenText(parent=self.root, text="", scale=0.055, fg=(1, 1, 1, 1), shadow=(0, 0, 0, 1),
                                 align=TextNode.ALeft, mayChange=True)
        self.msg = OnscreenText(parent=self.root, text="", scale=0.12, fg=(1, 0.95, 0.4, 1), shadow=(0, 0, 0, 1),
                                align=TextNode.ACenter, mayChange=True)
        self.btn_hint = DirectButton(parent=self.root, text="Hint", scale=0.06, command=self.toggle_hint,
                                     text_fg=(1, 1, 1, 1), frameColor=(0.4, 0.25, 0.12, 0.95), relief=DGG.FLAT,
                                     frameSize=(-2.2, 2.2, -0.6, 1.5), clickSound=None, rolloverSound=None)
        self.btn_leave = DirectButton(parent=self.root, text="Leave puzzle", scale=0.06, command=self.stop,
                                      text_fg=(1, 1, 1, 1), frameColor=(0.55, 0.2, 0.15, 0.95), relief=DGG.FLAT,
                                      frameSize=(-4.2, 4.2, -0.6, 1.5), clickSound=None, rolloverSound=None)
        self.scene = []                      # nodes created per puzzle (removed again on `clear`)

    # ---- mode switching --------------------------------------------------
    def start(self, station):
        """Enter jigsaw mode with a freshly painted and cut puzzle for `station`.

        The picture is painted from the station's seed plus a counter, so playing
        the same table again gives a new picture of the same topic.  The cursor is
        hidden (the paw replaces it) and the 3D game is frozen by the caller.

        Args:
            station: the `PuzzleStation` whose table the bear stands at.
        """
        self.station = station
        self.build(station)
        station.plays += 1
        self.root.show()
        self.active, self.complete, self.held, self.anim = True, False, None, None
        props = WindowProperties()
        props.setCursorHidden(True)
        self.g.win.requestProperties(props)

    def stop(self):
        """Leave jigsaw mode: remove the pieces, show the mouse cursor again and hand control back to the 3D game."""
        if not self.active:
            return
        self.active = False
        self.clear()
        self.root.hide()
        props = WindowProperties()
        props.setCursorHidden(False)
        self.g.win.requestProperties(props)

    def clear(self):
        """Delete all pieces, board decorations and confetti created for the current puzzle."""
        for n in self.scene:
            n.removeNode()
        self.scene, self.pieces, self.loose, self.confetti, self.hint_nodes = [], [], [], [], []
        self.msg.setText("")

    def toggle_hint(self):
        """Show or hide the ghost picture and the slot outlines on the board (the "Hint" button)."""
        self.hint_on = not self.hint_on
        for n in self.hint_nodes:
            (n.show if self.hint_on else n.hide)()

    # ---- construction ----------------------------------------------------
    def build(self, station):
        """Paint the picture, cut it into pieces and lay out the board and the tray.

        Layout (aspect2d units): the board is 1.44 x 1.08 and sits at the left; the
        loose pieces are scattered on the right (the tray).  Each piece is a node
        holding a textured polygon (the picture region it covers), a thin outline
        and a hidden drop shadow that appears while the piece is held.

        Args:
            station: the `PuzzleStation` (topic painter, seed and grid).
        """
        self.clear()
        cols, rows = station.grid
        aspect = self.g.getAspectRatio()
        wp, hp = 1.44, 1.08
        left, top = -aspect + 0.14, 0.56
        pw, ph = wp / cols, hp / rows
        seed = station.seed + 977 * station.plays
        cv = Canvas(320, 240)
        station.painter(cv, random.Random(seed))
        tex = cv.to_texture("puzzle")
        outlines = make_puzzle_outlines(cols, rows, pw, ph, random.Random(seed + 1))
        rng = random.Random(seed + 2)

        def add(node):
            """Remember `node` so it is deleted when the puzzle ends."""
            self.scene.append(node)
            return node

        cm = CardMaker("frame")
        cm.setFrame(-0.06, wp + 0.06, -hp - 0.06, 0.06)
        frame = add(self.felt.attachNewNode(cm.generate()))
        frame.setPos(left, 0, top)
        frame.setColor(0.5, 0.33, 0.15, 1)
        cm.setFrame(-0.03, wp + 0.03, -hp - 0.03, 0.03)
        felt = add(self.felt.attachNewNode(cm.generate()))
        felt.setPos(left, 0, top)
        felt.setColor(0.13, 0.36, 0.24, 1)
        tray_l = left + wp + 0.2
        cm.setFrame(0, max(0.5, aspect - 0.08 - tray_l), -1.45, 0.0)
        tray = add(self.felt.attachNewNode(cm.generate()))
        tray.setPos(tray_l, 0, 0.7)
        tray.setColor(0.42, 0.28, 0.14, 0.9)
        tray.setTransparency(TransparencyAttrib.MAlpha)
        cm.setFrame(0, wp, -hp, 0)
        ghost = add(self.felt.attachNewNode(cm.generate()))
        ghost.setPos(left, 0, top)
        ghost.setTexture(tex)
        ghost.setColor(1, 1, 1, 0.22)
        ghost.setTransparency(TransparencyAttrib.MAlpha)
        self.hint_nodes.append(ghost)

        for (r, c), poly in sorted(outlines.items()):
            ccx, ccz = (c + 0.5) * pw, -(r + 0.5) * ph
            rel = [(x - ccx, z - ccz) for x, z in poly]
            tx, tz = left + ccx, top + ccz
            piece = JigPiece(r, c, rel, tx, tz)
            holder = add(self.loose_layer.attachNewNode("piece"))
            vdata = GeomVertexData("piece", GeomVertexFormat.getV3t2(), Geom.UHStatic)
            vw = GeomVertexWriter(vdata, "vertex")
            tw = GeomVertexWriter(vdata, "texcoord")
            for (x, z), (ax, az) in zip(rel, poly):
                vw.addData3(x, 0, z)
                tw.addData2(ax / wp, (az + hp) / hp)
            prims = GeomTriangles(Geom.UHStatic)
            for a, b, c2 in triangulate(rel):
                prims.addVertices(a, b, c2)
            geom = Geom(vdata)
            geom.addPrimitive(prims)
            sh_node = GeomNode("shadow")
            sh_node.addGeom(geom)
            shadow = holder.attachNewNode(sh_node)
            shadow.setTextureOff(1)
            shadow.setColor(0, 0, 0, 0.4)
            shadow.setTransparency(TransparencyAttrib.MAlpha)
            shadow.setPos(0.022, 0, -0.022)
            shadow.hide()
            body_node = GeomNode("body")
            body_node.addGeom(geom)
            body = holder.attachNewNode(body_node)
            body.setTexture(tex)
            ls = LineSegs()
            ls.setThickness(2.0)
            ls.setColor(0.08, 0.08, 0.1, 0.85)
            ls.moveTo(rel[0][0], 0, rel[0][1])
            for x, z in rel[1:] + [rel[0]]:
                ls.drawTo(x, 0, z)
            holder.attachNewNode(ls.create())
            piece.holder, piece.shadow = holder, shadow
            slot = LineSegs()                                   # faint slot outline on the board
            slot.setThickness(1.0)
            slot.setColor(1, 1, 1, 0.35)
            slot.moveTo(tx + rel[0][0], 0, tz + rel[0][1])
            for x, z in rel[1:] + [rel[0]]:
                slot.drawTo(tx + x, 0, tz + z)
            self.hint_nodes.append(add(self.felt.attachNewNode(slot.create())))
            piece.move_to(rng.uniform(tray_l + 0.2, max(tray_l + 0.25, aspect - 0.3)), rng.uniform(-0.65, 0.5))
            self.pieces.append(piece)
        rng.shuffle(self.pieces)
        for p in self.pieces:                                   # random stacking order
            p.holder.reparentTo(self.loose_layer)
        self.loose = list(self.pieces)
        if not self.hint_on:
            for n in self.hint_nodes:
                n.hide()
        self.title.setText(station.topic)
        self.title.setPos(left, 0.74)
        self.info.setPos(left, 0.66)
        self.btn_hint.setPos(aspect - 0.45, 0, 0.84)
        self.btn_leave.setPos(aspect - 0.45, 0, 0.72)
        self.msg.setPos(left + wp / 2, 0.02)
        self.board = (left, top, wp, hp, pw, ph)
        self.update_info()

    def update_info(self):
        """Refresh the "pieces placed" counter."""
        done = sum(1 for p in self.pieces if p.placed)
        self.info.setText("Pieces in place: %d / %d     (drag with the left mouse button)" % (done, len(self.pieces)))

    # ---- input -----------------------------------------------------------
    def cursor(self):
        """Return the mouse position in aspect2d units (x, z), or None if the mouse is outside the window."""
        mw = self.g.mouseWatcherNode
        if not mw.hasMouse():
            return None
        return mw.getMouseX() * self.g.getAspectRatio(), mw.getMouseY()

    def mouse_down(self):
        """Left button pressed: pick up the top-most loose piece under the paw, if any."""
        cur = self.cursor()
        if not cur or self.anim or self.complete:
            return
        for p in reversed(self.loose):
            if point_in_poly(cur[0] - p.x, cur[1] - p.z, p.poly):
                self.held = p
                self.off = (p.x - cur[0], p.z - cur[1])
                p.holder.reparentTo(self.loose_layer)            # bring to front
                self.loose.remove(p)
                self.loose.append(p)
                p.shadow.show()
                return

    def mouse_up(self):
        """Left button released: drop the piece; if it lies close to its slot the paw presses it in."""
        p = self.held
        if not p:
            return
        self.held = None
        p.shadow.hide()
        _l, _t, _w, _h, pw, ph = self.board
        if math.hypot(p.x - p.tx, p.z - p.tz) < 0.38 * min(pw, ph):
            self.anim = {"p": p, "t": 0.0, "x0": p.x, "z0": p.z}

    # ---- per-frame update --------------------------------------------------
    def update(self, dt, t):
        """Advance the overlay by one frame: held piece, snap animation, paw, confetti and the end timer.

        Args:
            dt: seconds since the last frame.
            t: absolute time in seconds (idle paw motion).
        """
        if not self.active:
            return
        cur = self.cursor()
        paw_target = cur
        press_scale = 1.0
        if self.anim:
            a = self.anim
            a["t"] += dt
            p = a["p"]
            u = min(1.0, a["t"] / 0.2)
            e = u * u * (3 - 2 * u)
            p.move_to(a["x0"] + (p.tx - a["x0"]) * e, a["z0"] + (p.tz - a["z0"]) * e)
            paw_target = (p.x + 0.02, p.z - 0.01)
            if a["t"] > 0.2:                                      # the paw presses the piece into the board
                v = min(1.0, (a["t"] - 0.2) / 0.35)
                s = math.sin(math.pi * v)
                press_scale = 1 - 0.28 * s
                p.holder.setScale(1 + 0.06 * s)
                self.show_ring(p.tx, p.tz, v)
                if a["t"] >= 0.55:
                    self.finish_snap(p)
        elif self.held and cur:
            self.held.move_to(cur[0] + self.off[0], cur[1] + self.off[1])
        self.grab_amt += ((1.0 if self.held else 0.0) - self.grab_amt) * min(1.0, dt * 14)
        if paw_target:
            self.paw_pos = paw_target
            sc = (1 - 0.1 * self.grab_amt) * press_scale
            self.paw.show()
            self.arm.show()
            self.paw.setPos(paw_target[0], 0, paw_target[1])
            self.paw.setScale(sc)
            self.paw.setR(math.sin(t * 2.0) * 3 + 8 * self.grab_amt)
            ax, az = self.g.getAspectRatio() + 0.4, -1.4                      # the arm comes from the lower right
            vx, vz = paw_target[0] - ax, paw_target[1] - az
            ln = math.hypot(vx, vz) or 1.0
            self.arm.setPos(ax, 0, az)
            self.arm.setScale(1, 1, ln - 0.05)
            self.arm.setR(math.degrees(math.atan2(vx, vz)))
        else:
            self.paw.hide()
            self.arm.hide()
        for c in self.confetti:                                                 # falling confetti
            c[1] += c[3] * dt
            c[2] -= 0.35 * dt
            c[0].setPos(c[1] + math.sin(t * 3 + c[4]) * 0.03, 0, c[2])
            c[0].setR(math.degrees(t * 3 + c[4]))
            if c[2] < -1.2:
                c[2] = 1.1
        if self.complete:
            self.done_timer -= dt
            if self.done_timer <= 0:
                self.stop()

    def show_ring(self, x, z, v):
        """Show the expanding white ring that marks a piece being pressed into place at (x, z); v = 0..1 progress."""
        if self.ring_tex is None:
            cv = Canvas(64, 64, alpha=True)
            cv.curve([(0.5 + 0.42 * math.cos(2 * math.pi * i / 32), 0.5 + 0.42 * math.sin(2 * math.pi * i / 32))
                      for i in range(33)], 0.09, (1, 1, 1, 0.9))
            self.ring_tex = cv.to_texture("ring")
        if self.ring is None:
            cm = CardMaker("ring")
            cm.setFrame(-0.5, 0.5, -0.5, 0.5)
            self.ring = self.fx_layer.attachNewNode(cm.generate())
            self.ring.setTexture(self.ring_tex)
            self.ring.setTransparency(TransparencyAttrib.MAlpha)
        self.ring.show()
        self.ring.setPos(x, 0, z)
        self.ring.setScale(0.12 + 0.45 * v)
        self.ring.setColorScale(1, 1, 0.8, 0.6 * (1 - v))

    def finish_snap(self, p):
        """Lock the piece in its slot, update the counter and celebrate if the puzzle is complete."""
        p.move_to(p.tx, p.tz)
        p.holder.setScale(1)
        p.holder.reparentTo(self.board_layer)
        p.placed = True
        if p in self.loose:
            self.loose.remove(p)
        self.anim = None
        if self.ring is not None:
            self.ring.hide()
        self.update_info()
        if all(q.placed for q in self.pieces):
            self.celebrate()

    def celebrate(self):
        """The puzzle is finished: congratulate the player and rain confetti for a few seconds."""
        self.complete = True
        self.done_timer = 7.0
        self.station.done += 1
        self.msg.setText("Puzzle complete! Well done!")
        cm = CardMaker("confetti")
        cm.setFrame(-0.015, 0.015, -0.015, 0.015)
        aspect = self.g.getAspectRatio()
        for _ in range(70):
            n = self.fx_layer.attachNewNode(cm.generate())
            n.setColor(*random.choice([(0.95, 0.3, 0.4, 1), (0.3, 0.7, 0.95, 1), (1, 0.85, 0.2, 1),
                                       (0.4, 0.85, 0.4, 1), (0.8, 0.5, 0.9, 1)]))
            x, z = random.uniform(-aspect, aspect), random.uniform(0.2, 1.3)
            self.confetti.append([n, x, z, random.uniform(-0.05, 0.05), random.uniform(0, 6)])
            self.scene.append(n)


# --------------------------------------------------------------------------
# Room: places furniture in a building's local frame
#   lx = sideways offset from the building centre, u = distance from the
#   front wall's inner face towards the back wall.
# --------------------------------------------------------------------------
class Room:
    """Furniture-placement helper that works in a building's local frame.

    Interiors would be tedious to specify in world coordinates because buildings
    face different ways.  A Room converts two simple numbers - `lx`, the sideways
    offset from the building centre, and `u`, the distance from the front wall's
    inner face towards the back wall - into world coordinates, and offers
    one-line helpers for boxes, cylinders, chairs, tables, shelves, counters,
    plants, lamps and staff bears.  All visuals go into the building's `ins`
    interior node (which is flattened for speed); items may also receive a
    collision mask so the player collides with them.
    """
    def __init__(self, game, ins, cx, cy, w, d, h, f, t):
        """Store the building's geometry.

        Args:
            game: the TeddyTown instance (used to create collision solids and staff).
            ins: NodePath that receives all interior visuals.
            cx, cy: world centre of the building.
            w, d, h: outer width (X), depth (Y) and height of the building.
            f: +1/-1, which Y-direction the front wall (street side) faces.
            t: wall thickness; the usable interior is smaller by 2*t each way.
        """
        self.g, self.ins, self.f, self.h, self.t, self.cx = game, ins, f, h, t, cx
        self.fy = cy + f * d / 2
        self.iw, self.idp = w - 2 * t, d - 2 * t
        self.ceil = h - 0.3

    def P(self, lx, u):
        """Convert room-local coordinates to world (x, y).

        Args:
            lx: sideways offset from the building centre (X axis).
            u: depth from the front wall's inner face; increases towards the back wall.

        Returns:
            (x, y) in world coordinates.
        """
        return (self.cx + lx, self.fy - self.f * (self.t + u))

    def hdg(self, dx, dy):
        """Return the heading (degrees) that makes a bear look along the world vector (dx, dy).
        """
        return math.degrees(math.atan2(-dx, dy))

    def face(self):  # heading that looks at the entrance
        """Heading that makes a bear look at the entrance (towards the street).
        """
        return self.hdg(0, self.f)

    def away(self):  # heading that looks at the back wall
        """Heading that makes a bear look at the back wall (away from the entrance).
        """
        return self.hdg(0, -self.f)

    def box(self, color, lx, u, z0, sx, sy, sz, mask=None):
        """Place a coloured box inside the room, optionally solid.

        Args:
            color: (r, g, b).
            lx, u: room-local position of the box centre.
            z0: height of the box's bottom above the floor.
            sx, sy, sz: edge lengths along X, Y (world axes) and Z.
            mask: collision bit mask (e.g. WALL, FLOOR) or None for decoration only.

        Returns:
            The NodePath of the visible box.
        """
        x, y = self.P(lx, u)
        zc = GZ + z0 + sz / 2
        n = prim(self.ins, "box", color, (x, y, zc), (sx, sy, sz))
        if mask is not None:
            self.g.solid((x, y, zc), (sx / 2, sy / 2, sz / 2), mask)
        return n

    def cyl(self, color, lx, u, z0, rx, ry, hz, mask=None):
        """Place a vertical cylinder (pots, table legs, barrels ...) in the room.

        Args:
            color: (r, g, b).
            lx, u: room-local position of the cylinder axis.
            z0: height of the base above the floor.
            rx, ry: radii along X and Y.
            hz: height.
            mask: collision mask or None; collisions use the bounding box.
        """
        x, y = self.P(lx, u)
        n = prim(self.ins, "cyl", color, (x, y, GZ + z0), (rx, ry, hz))
        if mask is not None:
            self.g.solid((x, y, GZ + z0 + hz / 2), (rx, ry, hz / 2), mask)
        return n

    def sph(self, color, lx, u, zc, rx, ry=None, rz=None):
        """Place a sphere or ellipsoid (fruit, lamp shades, leaves ...).

        Args:
            color: (r, g, b).
            lx, u: room-local position of the centre.
            zc: height of the centre above the floor.
            rx, ry, rz: radii; ry and rz default to rx for a true sphere.
        """
        x, y = self.P(lx, u)
        return prim(self.ins, "sphere", color, (x, y, GZ + zc), (rx, ry or rx, rz or rx))

    def glow(self, color, lx, u, zc, r):
        """Place a sphere that ignores lighting so it looks self-illuminated.

        Used for lamp bulbs, candles and the fireplace glow.
        """
        n = self.sph(color, lx, u, zc, r)
        n.setLightOff()
        return n

    def counter(self, lx, u, sx, sy, col=WOOD, top=CREAMW):
        """Build a shop/desk counter: a solid body with a lighter worktop slab.

        Args:
            lx, u: room-local centre; sx, sy: width and depth.
            col: body colour; top: worktop colour.
        """
        self.box(col, lx, u, 0, sx, sy, 1.0, WALL)
        self.box(top, lx, u, 1.0, sx + 0.12, sy + 0.12, 0.06)

    def rug(self, lx, u, sx, sy, col):
        """Lay a flat rug with a lighter border on the floor (decoration only).

        Args:
            lx, u: centre; sx, sy: size; col: main rug colour.
        """
        self.box(mix(col, (1, 1, 1), 0.5), lx, u, 0, sx + 0.3, sy + 0.3, 0.012)
        self.box(col, lx, u, 0.012, sx, sy, 0.012)
        for k in (-1, 0, 1):                                   # woven stripes across the rug
            self.box(mix(col, (1, 1, 1), 0.55), lx, u + k * sy * 0.28, 0.024, sx * 0.92, 0.05, 0.004)
        for k in range(int(sx / 0.18)):                        # fringe at both short ends
            for e in (-1, 1):
                self.box(mix(col, (1, 1, 1), 0.7), lx - sx / 2 + 0.09 + k * 0.18, u + e * (sy / 2 + 0.2), 0.0, 0.05, 0.12, 0.008)

    def wall_clock(self, lx, z):
        """Hang a round wall clock on the back wall, facing into the room.

        A cream dial with a dark rim, twelve hour ticks and two hands.  The disc
        is a cylinder turned so its flat face points away from the wall.

        Args:
            lx: sideways position; z: height of the clock centre above the floor.
        """
        x, y = self.P(lx, self.idp - 0.03)
        pitch = -90 * self.f
        zc = GZ + z
        prim(self.ins, "cyl", (0.25, 0.15, 0.08), (x, y, zc), (0.34, 0.34, 0.05), (0, pitch, 0))
        prim(self.ins, "cyl", (0.98, 0.96, 0.9), (x, y + self.f * 0.01, zc), (0.3, 0.3, 0.05), (0, pitch, 0))
        for k in range(12):
            a = k * math.pi / 6
            prim(self.ins, "box", (0.1, 0.08, 0.06), (x + math.cos(a) * 0.25, y + self.f * 0.065, zc + math.sin(a) * 0.25),
                 (0.02, 0.012, 0.05 if k % 3 == 0 else 0.03), (0, 0, -math.degrees(a) + 90))
        prim(self.ins, "box", (0.1, 0.08, 0.06), (x + 0.04, y + self.f * 0.07, zc + 0.06), (0.025, 0.012, 0.2), (0, 0, -35))
        prim(self.ins, "box", (0.1, 0.08, 0.06), (x - 0.03, y + self.f * 0.075, zc - 0.03), (0.02, 0.012, 0.14), (0, 0, 55))

    def plant(self, lx, u):
        """Place a solid potted plant (a pot with three leafy spheres of slightly varied green).
        """
        self.cyl((0.6, 0.35, 0.2), lx, u, 0, 0.22, 0.22, 0.38, WALL)
        for dx, dy, z, r in ((0, 0, 0.7, 0.3), (0.12, 0.08, 0.95, 0.22), (-0.1, -0.06, 0.55, 0.22)):
            self.sph((0.2, 0.55 + random.uniform(0, 0.15), 0.25), lx + dx, u + dy, z, r)

    def lamp(self, lx, u, drop=0.6):
        """Hang a glowing ceiling lamp from a thin cord.

        Args:
            lx, u: room-local position under the ceiling.
            drop: how far the shade hangs below the ceiling.
        """
        x, y = self.P(lx, u)
        prim(self.ins, "cyl", (0.1, 0.1, 0.1), (x, y, self.ceil - drop), (0.015, 0.015, drop))
        self.glow((1.0, 0.9, 0.6), lx, u, self.ceil - drop - 0.1 - GZ, 0.22)
        halo = glassify(self.sph((1.0, 0.9, 0.6), lx, u, self.ceil - drop - 0.1 - GZ, 0.55), 0.14)   # soft light halo
        halo.setLightOff()
        halo.setDepthWrite(False)

    def chair(self, lx, u, dirn, col=(0.55, 0.35, 0.2)):
        """Place a wooden chair with four legs, a seat and a backrest.

        The chair is "floor only" for collision, so the player can step onto it but
        is not blocked by it.

        Args:
            lx, u: room-local position of the seat centre.
            dirn: (dx, dy) world direction the sitter faces; the backrest is put on the
                opposite side.
            col: wood colour.
        """
        x, y = self.P(lx, u)
        dx, dy = dirn
        prim(self.ins, "box", col, (x, y, GZ + 0.45), (0.5, 0.5, 0.06))
        bx, by = x - dx * 0.22, y - dy * 0.22
        size = (0.06, 0.5, 0.5) if abs(dx) > 0.5 else (0.5, 0.06, 0.5)
        prim(self.ins, "box", col, (bx, by, GZ + 0.72), size)
        for sx_, sy_ in ((-.2, -.2), (.2, -.2), (-.2, .2), (.2, .2)):
            prim(self.ins, "box", DWOOD, (x + sx_, y + sy_, GZ + 0.21), (0.05, 0.05, 0.42))
        self.g.solid((x, y, GZ + 0.22), (0.25, 0.25, 0.22), FLOOR)

    def round_table(self, lx, u, r=0.55):
        """Place a round cafe table (top, pedestal, base, and a cup of coffee).

        Args:
            lx, u: centre; r: tabletop radius.  The collision shape is a bounding box.
        """
        self.cyl((0.9, 0.85, 0.75), lx, u, 0.72, r, r, 0.05)
        self.cyl((0.3, 0.2, 0.15), lx, u, 0.04, 0.07, 0.07, 0.68)
        self.cyl((0.3, 0.2, 0.15), lx, u, 0, 0.28, 0.28, 0.04)
        self.g.solid((*self.P(lx, u), GZ + 0.39), (r, r, 0.39), WALL | FLOOR)
        self.cyl((1, 1, 1), lx + 0.2, u, 0.77, 0.07, 0.07, 0.07)       # cup
        self.cyl((0.4, 0.22, 0.1), lx + 0.2, u, 0.835, 0.055, 0.055, 0.005)

    def rect_table(self, lx, u, sx, sy):
        """Place a rectangular table with four legs and an open book on it.

        Args:
            lx, u: centre; sx, sy: tabletop size.  Solid for collision.
        """
        self.box(WOOD, lx, u, 0.7, sx, sy, 0.08)
        for a in (-1, 1):
            for b in (-1, 1):
                self.box(DWOOD, lx + a * (sx / 2 - 0.1), u + b * (sy / 2 - 0.1), 0, 0.08, 0.08, 0.7)
        self.g.solid((*self.P(lx, u), GZ + 0.39), (sx / 2, sy / 2, 0.39), WALL | FLOOR)
        self.box((0.2, 0.3, 0.6), lx - 0.4, u, 0.78, 0.3, 0.22, 0.04)  # open book
        self.box((0.85, 0.85, 0.8), lx - 0.4, u, 0.82, 0.28, 0.2, 0.01)

    def bench(self, lx, u, length, side, col=WOOD):
        """Place a long bench against a wall.

        Args:
            lx, u: centre; length: size along the depth axis.
            side: +1/-1, which side (X direction) the backrest is on, i.e. where the wall is.
            col: wood colour.
        """
        self.box(col, lx, u, 0.42, 0.5, length, 0.06)
        self.box(col, lx + side * 0.22, u, 0.45, 0.07, length, 0.5)
        for e in (-1, 1):
            self.box(DWOOD, lx, u + e * (length / 2 - 0.1), 0, 0.4, 0.07, 0.42)
        self.g.solid((*self.P(lx, u), GZ + 0.22), (0.25, length / 2, 0.22), FLOOR)

    def armchair(self, lx, u, col):
        """Place a padded armchair (seat, backrest and two armrests), solid and step-on-able.
        """
        self.box(col, lx, u, 0, 1.0, 1.0, 0.42, WALL | FLOOR)
        self.box(col, lx, u + 0.4, 0.4, 1.0, 0.2, 0.5)
        for s in (-1, 1):
            self.box(mix(col, (0, 0, 0), 0.2), lx + s * 0.45, u, 0.4, 0.14, 0.9, 0.25)

    def shelf(self, lx, u, length, along, side, pal, levels=4, height=2.4):
        """Build a bookshelf/goods shelf with frame, planks and rows of coloured items.

        Args:
            lx, u: centre of the shelf unit.
            length: how long the shelf is along its wall.
            along: "x" if it runs sideways (back wall) or "y" if it runs along the depth
                (side wall).
            side: +1/-1, towards which side wall a "y" shelf's back panel sits.
            pal: list of colours randomly chosen for the books/goods.
            levels: number of shelf rows; height: total shelf height.
        """
        gap = height / levels
        if along == "x":
            sx, sy = length, 0.5
            self.box(DWOOD, lx, u + 0.22, 0, length, 0.06, height)
        else:
            sx, sy = 0.5, length
            self.box(DWOOD, lx + side * 0.22, u, 0, 0.06, length, height)
        for k in range(levels + 1):
            self.box(WOOD, lx, u, 0.04 + k * gap, sx, sy, 0.05)
        n = max(1, int(length / 0.5))
        cw = length / n * 0.85
        for k in range(levels):
            z0 = 0.09 + k * gap
            for i in range(n):
                off = -length / 2 + (i + 0.5) * length / n
                bh = random.uniform(0.35, 0.55) * gap / 0.6
                col = random.choice(pal)
                if along == "x":
                    self.box(col, lx + off, u, z0, cw, 0.3, bh)
                else:
                    self.box(col, lx, u + off, z0, 0.3, cw, bh)
        self.g.solid((*self.P(lx, u), GZ + height / 2), (sx / 2, sy / 2, height / 2), WALL)

    def staff(self, role, lx, u, face, sit=False, **kw):
        """Place a staff or customer bear at a room-local position.

        Args:
            role: dialog role key (e.g. "librarian", "barista", "customer").
            lx, u: room-local position.
            face: heading the bear looks at when idle.
            sit: if True the bear sits (use together with a chair/bench).
            **kw: appearance options forwarded to `Bear` (hat, glasses, apron, fur ...).
        """
        x, y = self.P(lx, u)
        self.g.add_staff(x, y, GZ + (0.06 if sit else 0), face, sit, role=role, **kw)


# --------------------------------------------------------------------------
# The game
# --------------------------------------------------------------------------
class TeddyTown(ShowBase):
    """The game application: builds the town, runs physics, NPCs, cats and dialogs.

    Responsibilities:
      * world construction (roads, buildings with furnished interiors, scenery);
      * player physics via Panda3D's collision system (a pusher for walls and a
        gravity handler for floors, stairs and roofs);
      * the update tasks for the player, NPCs/cats, doors and the follow camera;
      * the dialog system with three selectable answers;
      * the HUD (help text, height, location, carried items).
    """
    START = Point3(0, -16, 1.0)

    def __init__(self):
        """Initialise the window and construct the whole game in the right order.

        Order matters: lights first, then the town (which also creates interior staff),
        then the player and its physics, walking bears, cats, camera, controls, HUD and
        dialog UI, and finally the per-frame tasks are registered.
        """
        ShowBase.__init__(self)
        random.seed(7)
        self.disableMouse()
        self.camLens.setNear(0.15)
        self.camLens.setFov(70)
        self.setBackgroundColor(0.55, 0.78, 0.96)
        self.render.setAttrib(RescaleNormalAttrib.makeDefault())
        self.render.setTwoSided(True)

        self.world = self.render.attachNewNode("world")  # static scenery (flattened for speed)
        self.rects, self.npcs, self.doors, self.buildings = [], [], [], []
        self.smokes, self.tree_pos, self.pond_pos = [], [], (0, 0)
        self.puzzles = []                                   # jigsaw stations in the library
        rng0 = random.Random(time.time_ns())                 # NOT the fixed world seed: new topics every launch
        self.puzzle_topics = rng0.sample(range(len(TOPICS)), 4)
        self.puzzle_seed = rng0.randrange(10 ** 9)
        self.items, self.talking, self.place, self.toast_until, self.toast = [], None, "outside", 0.0, ""
        self.setup_lights()
        self.build_town()
        self.setup_water_effects()
        self.setup_life()
        self.setup_player()
        self.spawn_npcs()
        self.spawn_cats()
        self.setup_camera()
        self.setup_controls()
        self.setup_hud()
        self.setup_dialog()
        self.setup_jigsaw()
        self.taskMgr.add(self.move_task, "move", sort=10)
        self.taskMgr.add(self.npc_task, "npcs", sort=11)
        self.taskMgr.add(self.fx_task, "fx", sort=12)
        self.taskMgr.add(self.jig_task, "jig", sort=9)
        self.taskMgr.add(self.cam_task, "cam", sort=50)

    # ---- helpers --------------------------------------------------------
    def solid(self, center, half, mask):
        """Create an invisible axis-aligned box collider in world space.

        Args:
            center: (x, y, z) centre.
            half: (hx, hy, hz) half extents.
            mask: bit mask saying what the box is for: WALL blocks the player
                sideways, FLOOR can be stood upon, CAMB blocks the camera.

        Returns:
            The NodePath that holds the collision node.
        """
        cn = CollisionNode("solid")
        cn.addSolid(CollisionBox(Point3(*center), *half))
        cn.setFromCollideMask(BitMask32.allOff())
        cn.setIntoCollideMask(mask)
        return self.render.attachNewNode(cn)

    def block(self, kind, color, center, size, mask, hpr=(0, 0, 0)):
        """Create a visible box together with a matching solid collider.

        Args:
            kind: primitive name (normally "box").
            color: (r, g, b).
            center: world position of the centre.
            size: full edge lengths.
            mask: collision mask (see `solid`).
            hpr: optional rotation of the visible part.

        Returns:
            The collision NodePath.
        """
        prim(self.world, kind, color, center, size, hpr)
        return self.solid(center, (size[0] / 2, size[1] / 2, size[2] / 2), mask)

    def label(self, text, pos, scale, h=0, color=(1, 1, 1, 1), parent=None):
        """Create flat, unlit text (sign boards, signposts, menus) in the world.

        Args:
            text: the string to show.
            pos: world position; scale: text size; h: heading in degrees (text faces
                -Y at heading 0, so turn it 180 to read from the north).
            color: (r, g, b, a) text colour.
            parent: node to attach to; defaults to the static `world` node.
        """
        tn = TextNode("t")
        tn.setText(text)
        tn.setAlign(TextNode.ACenter)
        tn.setTextColor(*color)
        np = (parent or self.world).attachNewNode(tn.generate())
        np.setPos(*pos)
        np.setScale(scale)
        np.setH(h)
        np.setLightOff()
        return np

    def setup_lights(self):
        """Create the scene lighting.

        A bluish ambient light fills shadows, a warm directional "sun" shades the
        surfaces, and a third warm ambient light (`warm_np`) is applied only inside
        buildings so interiors feel cosy.
        """
        amb = AmbientLight("amb")
        amb.setColor((0.5, 0.55, 0.65, 1))
        self.render.setLight(self.render.attachNewNode(amb))
        sun = DirectionalLight("sun")
        sun.setColor((0.95, 0.9, 0.78, 1))
        n = self.render.attachNewNode(sun)
        n.setHpr(-35, -50, 0)
        self.render.setLight(n)
        warm = AmbientLight("warm")
        warm.setColor((0.3, 0.23, 0.13, 1))
        self.warm_np = self.render.attachNewNode(warm)  # extra glow used inside buildings

    def inside_rect(self, x, y):
        """Return True if the point (x, y) lies inside any rectangle in `self.rects`.

        The rectangles mark buildings, stairs, ponds, stalls and similar areas; trees,
        bushes and flowers use this test so they are never planted inside them.
        """
        return any(a <= x <= b and c <= y <= d for a, b, c, d in self.rects)

    def indoors(self, pos):
        """Return True if the point `pos` is inside a building (below its roof).

        Used to decide which light the bears' eyes react to: light blue irises
        indoors, cyan/green in sunlight outdoors.  Standing on a roof counts as
        outdoors.

        Args:
            pos: a Point3 / Vec3 world position.
        """
        for _name, cx, cy, w, d, h in self.buildings:
            if abs(pos.x - cx) < w / 2 and abs(pos.y - cy) < d / 2 and pos.z < h - 0.5:
                return True
        return False

    def add_staff(self, x, y, z, face, sit=False, **kw):
        """Create a stationary staff, vendor, customer or resident bear.

        Args:
            x, y, z: world position (z already includes seating offsets).
            face: idle heading in degrees.
            sit: seated bear (customers) instead of standing staff.
            **kw: `role` (dialog key), optional `name`, `fur`, `scarf` and any
                accessory options accepted by `Bear`.

        Returns:
            The created `Bear`.
        """
        role = kw.pop("role", "resident")
        name = kw.pop("name", None) or random.choice(NAMES)
        fur = kw.pop("fur", None) or random.choice(FURS)
        scarf = kw.pop("scarf", None) or random.choice(SCARVES)
        if role in ("resident", "customer") and not ({"apron", "hat", "sash"} & set(kw)) and random.random() < 0.5:
            kw["dungarees"] = random.choice(DUNGAREE_COLORS)     # some residents and visitors wear dungarees
        b = Bear(self.render, fur, scarf, **kw)
        if role != "vendor":
            b.set_outdoor(False, instant=True)                    # created inside a building: light-blue eyes
        self.add_npc_collider(b)
        n = Npc(b, pos=(x, y, z), face=face, mode="sit" if sit else "staff")
        n.role, n.name = role, name
        self.npcs.append(n)
        return b

    def spawn_cats(self):
        """Create eight street cats, each with a different coat.

        The nine entries of CAT_COATS (black, ginger/grey/brown tabby, white,
        calico, tuxedo, Siamese, blue-grey) are shuffled and the first eight are
        used so every cat looks different.  Each cat is put on the street graph
        and registered in `self.npcs`, which means it is updated every frame
        and can be talked to with the F key like the bears.
        """
        graph = build_graph()
        coats = CAT_COATS[:]
        random.shuffle(coats)
        self.cats = []
        for coat in coats[:8]:
            c = Cat(self.render, coat, graph)
            self.cats.append(c)
            self.npcs.append(c)

    def add_npc_collider(self, bear):
        """Give a bear a small sphere collider so the player cannot walk through it.

        The sphere is only an "into" solid (WALL), meaning it pushes the player but
        does not itself react to anything.
        """
        cn = CollisionNode("npc")
        cn.addSolid(CollisionSphere(0, 0, 0.9, 0.38))
        cn.setFromCollideMask(BitMask32.allOff())
        cn.setIntoCollideMask(WALL)
        bear.root.attachNewNode(cn)

    # ---- world ----------------------------------------------------------
    def build_town(self):
        """Construct all static scenery and buildings.

        Steps: ground and roads, sidewalks and markings, plaza, hedge boundary, the
        six buildings (each with a furnished interior and staff), fountain, street
        furniture, plaza details (statue, flowerbeds, flag, fruit stall), pond, parked
        cars, bus stop, trees, flowers and bushes, and clouds.  At the end everything
        that is static is flattened into a few big meshes for speed.
        """
        r = self.world
        grass, road, walk = (0.35, 0.65, 0.3), (0.23, 0.23, 0.25), (0.78, 0.77, 0.72)
        white = (0.95, 0.95, 0.9)

        prim(r, "box", grass, (0, 0, -0.1), (200, 200, 0.2))
        self.solid((0, 0, GZ - 1), (120, 120, 1), FLOOR)
        prim(r, "box", road, (0, 0, 0), (100, 8, 0.04))
        prim(r, "box", road, (0, -15, 0), (8, 70, 0.04))              # cross street ends at the plaza
        prim(r, "box", (0.7, 0.68, 0.62), (0, 23, 0), (22, 6, 0.08))  # paved plaza in front of Town Hall
        for k in range(-5, 6):
            prim(r, "box", (0.62, 0.6, 0.55), (k * 2, 23, 0.045), (0.08, 6, 0.01))
        for sx in (-1, 1):
            for sy in (-1, 1):
                prim(r, "box", walk, (sx * 27, sy * 6, 0), (46, 4, 0.08))
            prim(r, "box", walk, (sx * 6, 14, 0), (4, 12, 0.08))
            prim(r, "box", walk, (sx * 6, -29, 0), (4, 42, 0.08))
        for i in range(-48, 49, 4):
            if abs(i) > 5:
                prim(r, "box", white, (i, 0, 0.025), (2, 0.2, 0.01))
        for i in range(-48, 19, 4):
            if abs(i) > 5 or True:
                if abs(i) > 5:
                    prim(r, "box", white, (0, i, 0.026), (0.2, 2, 0.01))
        for k in range(-3, 4):
            for s in (-1, 1):
                prim(r, "box", white, (s * 6, k * 1.0, 0.03), (3.0, 0.5, 0.01))
                prim(r, "box", white, (k * 1.0, s * 6, 0.03), (0.5, 3.0, 0.01))

        self.street_details()
        for (x, y, sx, sy) in ((0, 47, 96, 2), (0, -47, 96, 2), (47, 0, 2, 96), (-47, 0, 2, 96)):
            self.block("box", (0.18, 0.45, 0.2), (x, y, 1.5), (sx, sy, 3), WALL | CAMB)

        # ---- buildings ----
        self.building("LIBRARY", -17, 13, 14, 10, 4.0, (0.72, 0.45, 0.35), (0.35, 0.2, 0.12), dw=2.2,
                      stair_side=-1, steps=10, win_front=(-4.2, 4.2), inner=(0.9, 0.82, 0.66),
                      floor=((0.55, 0.38, 0.22), None), furnish=self.furnish_library)
        self.building("GENERAL STORE", 17, 13, 12, 9, 3.6, (0.9, 0.8, 0.55), (0.2, 0.4, 0.6), dw=2.2,
                      stair_side=1, steps=9, awning=True, win_front=(-3.8, 3.8), inner=(0.95, 0.9, 0.75),
                      floor=((0.6, 0.45, 0.28), None), furnish=self.furnish_store)
        self.building("CAFE", -17, -13, 9, 8, 3.2, (0.6, 0.75, 0.85), (0.6, 0.15, 0.15), dw=1.8,
                      awning=True, win_front=(-3.0, 3.0), win_side=(2.5, 5.0), inner=(0.96, 0.9, 0.8),
                      floor=((0.92, 0.9, 0.84), (0.36, 0.3, 0.28)), furnish=self.furnish_cafe)
        self.building("POST OFFICE", 17, -13, 10, 8, 3.2, (0.85, 0.6, 0.6), (0.25, 0.25, 0.5), dw=2.0,
                      win_front=(-3.2, 3.2), win_side=(2.5,), inner=(0.88, 0.9, 0.95),
                      floor=((0.7, 0.72, 0.76), (0.55, 0.57, 0.62)), furnish=self.furnish_post)
        self.building("TOWN HALL", 0, 30, 8, 8, 5.5, (0.88, 0.85, 0.78), (0.3, 0.18, 0.1), dw=2.6, dh=3.0,
                      win_front=(-2.7, 2.7), win_side=(3.0,), win_z=(1.0, 3.2), inner=(0.93, 0.9, 0.82),
                      floor=((0.8, 0.78, 0.72), (0.5, 0.48, 0.45)), furnish=self.furnish_hall, hall=True)
        self.building("", -33, -14, 6, 6, 3.0, (0.95, 0.85, 0.7), (0.4, 0.22, 0.12), dw=1.5, dh=2.3,
                      win_front=(-1.9, 1.9), win_side=(2.7,), win_hw=0.5, gable=(0.65, 0.2, 0.2),
                      inner=(0.95, 0.88, 0.78), floor=((0.6, 0.42, 0.26), None),
                      furnish=self.furnish_house_a)
        self.building("", 35, 14, 6, 6, 3.0, (0.8, 0.88, 0.7), (0.4, 0.22, 0.12), dw=1.5, dh=2.3,
                      win_front=(-1.9, 1.9), win_side=(2.7,), win_hw=0.5, gable=(0.3, 0.35, 0.6),
                      inner=(0.9, 0.93, 0.85), floor=((0.6, 0.42, 0.26), None),
                      furnish=self.furnish_house_b)

        self.fountain()
        self.street_furniture()
        self.plaza_details()
        self.pond(-33, 31)
        self.parked_cars()
        self.bus_stop(30, -8.2)
        self.trees()
        self.flowers_and_bushes()
        self.add_shadows()
        self.grass_and_pebbles()
        self.sun_and_clouds()
        self.block("box", (0.7, 0.5, 0.3), (-27, 9.6, 0.55), (1.0, 1.0, 1.0), WALL | FLOOR | CAMB)
        self.block("box", (0.65, 0.45, 0.25), (-27, 10.9, 0.5), (0.9, 0.9, 0.9), WALL | FLOOR | CAMB)
        self.world.flattenStrong()

    # ---- building construction -----------------------------------------
    def wall(self, axis, fixed, s0, s1, t, h, color, inner_col, isign, ins, holes, style=None):
        """Wall segment with rectangular openings. holes: (centre, half-width, z0, z1).
        Openings starting above the floor become windows (glass + frame + invisible barrier)."""
        holes = sorted(holes)
        pieces, cur = [], s0
        for c, hw, z0, z1 in holes:
            if c - hw > cur:
                pieces.append((cur, c - hw, 0, h))
            if z0 > 0:
                pieces.append((c - hw, c + hw, 0, z0))
            if z1 < h:
                pieces.append((c - hw, c + hw, z1, h))
            cur = c + hw
        if cur < s1:
            pieces.append((cur, s1, 0, h))

        def pt(a, off, z):
            """Build a 3D point for the current wall: `a` is the position along the wall,
            `off` the offset across its thickness, `z` the height.
            """
            return (a, fixed + off, z) if axis == "x" else (fixed + off, a, z)

        def sz(a, b, z):
            """Build a size triple for the current wall: `a` is the length along the wall,
            `b` the thickness, `z` the height.
            """
            return (a, b, z) if axis == "x" else (b, a, z)

        for a, b, za, zb in pieces:
            m, L, zc, zh = (a + b) / 2, b - a, (za + zb) / 2, zb - za
            self.block("box", color, pt(m, 0, zc), sz(L, t, zh), WALL | CAMB)
            prim(ins, "box", inner_col, pt(m, isign * (t / 2 + 0.02), zc), sz(L, 0.04, zh))
            self.wall_texture(axis, fixed, a, b, za, zb, t, color, isign, style)
        for c, hw, z0, z1 in holes:
            if z0 <= 0:
                continue
            zm = (z0 + z1) / 2
            glass = prim(self.world, "box", (0.65, 0.85, 0.98), pt(c, 0, zm), sz(2 * hw, 0.05, z1 - z0))
            glassify(glass, 0.35)
            self.solid(pt(c, 0, zm), tuple(v / 2 for v in sz(2 * hw, 0.05, z1 - z0)), WALL)
            o = -isign * (t / 2 + 0.04)
            white = (0.96, 0.96, 0.93)
            prim(self.world, "box", white, pt(c, o, z0 - 0.04), sz(2 * hw + 0.3, 0.16, 0.08))
            prim(self.world, "box", white, pt(c, o, z1 + 0.04), sz(2 * hw + 0.2, 0.12, 0.08))
            prim(self.world, "box", white, pt(c - hw - 0.04, o, zm), sz(0.08, 0.12, z1 - z0))
            prim(self.world, "box", white, pt(c + hw + 0.04, o, zm), sz(0.08, 0.12, z1 - z0))
            prim(self.world, "box", white, pt(c, o * 0.5, zm), sz(0.05, 0.07, z1 - z0))
            prim(self.world, "box", white, pt(c, o * 0.5, zm), sz(2 * hw, 0.07, 0.05))
            glint = glassify(prim(self.world, "box", (1, 1, 1), pt(c - hw * 0.35, o * 0.2, zm), sz(0.12, 0.012, (z1 - z0) * 0.8),
                                 (0, 25, 0) if axis == "y" else (0, 0, 25)), 0.22)       # diagonal reflection streak
            glint.setLightOff()
            glint.setDepthWrite(False)

    def building(self, name, cx, cy, w, d, h, wall, doorcol, dw=2.0, dh=2.4, stair_side=0, steps=0,
                 awning=False, win_front=(), win_side=(), win_back=(), win_hw=0.85, win_z=(0.9, 2.3),
                 gable=None, inner=(0.93, 0.88, 0.75), floor=((0.55, 0.38, 0.22), None),
                 furnish=None, hall=False):
        """Build one hollow, furnished, enterable building.

        Creates the four walls (with a door opening and window openings), a walkable
        roof slab, ceiling and floor, a sliding door, exterior decoration (sign,
        awning, flower boxes, bushes, door mat), optional outside stairs up to the roof
        with solid side rails, optional gabled roof and fence, roof props and safety
        railings, and finally calls `furnish` to fill the interior and populate it
        with staff.

        Args:
            name: sign text ("" for private houses).
            cx, cy, w, d, h: centre, outer width, depth and height.
            wall: (r, g, b) wall colour; doorcol: door leaf colour.
            dw, dh: door opening width and height.
            stair_side: -1/+1 to put roof stairs on the west/east wall, 0 for none;
                steps: number of steps.
            awning: add a striped awning over the entrance.
            win_front, win_side, win_back: window centres along each wall.
            win_hw, win_z: window half-width and (bottom, top) height.
            gable: (r, g, b) roof colour to build a pitched roof instead of a flat one.
            inner: interior wall colour; floor: (colour1, colour2-or-None) for plain
                or checkerboard floors.
            furnish: callback taking a `Room`, used to place furniture and staff.
            hall: add the Town Hall's tower, columns and entrance steps.
        """
        r = self.world
        t = 0.3
        f = -1 if cy > 0 else 1                      # the side facing the main street
        fy = cy + f * d / 2
        x0, x1 = cx - w / 2, cx + w / 2
        y_front = fy - f * t / 2
        y_back = cy - f * d / 2 + f * t / 2
        iw, idp = w - 2 * t, d - 2 * t
        ins = self.render.attachNewNode("interior")
        z0w, z1w = win_z
        cfg = BUILDING_DETAILS.get(name or "HOUSE", {})
        style = cfg.get("style", "siding" if gable else "brick")

        def uy(u):
            """Convert an interior depth `u` to the world Y coordinate of that depth.
            """
            return fy - f * (t + u)

        def hole(c):
            """Describe a window opening centred at `c` as (centre, half-width, bottom, top).
            """
            return (c, win_hw, z0w, z1w)

        fronts = [cx + lx for lx in win_front]
        self.wall("x", y_front, x0, x1, t, h, wall, inner, -f, ins,
                  [(cx, dw / 2, 0, dh)] + [hole(c) for c in fronts], style=style)
        self.wall("x", y_back, x0, x1, t, h, wall, inner, f, ins, [hole(cx + lx) for lx in win_back], style=style)
        s0, s1 = cy - d / 2 + t, cy + d / 2 - t
        sh = [hole(uy(u)) for u in win_side]
        self.wall("y", x0 + t / 2, s0, s1, t, h, wall, inner, 1, ins, sh, style=style)
        self.wall("y", x1 - t / 2, s0, s1, t, h, wall, inner, -1, ins, sh, style=style)

        # roof slab (walkable from above), ceiling, floor
        self.solid((cx, cy, h - 0.15), (w / 2, d / 2, 0.15), FLOOR | CAMB)
        prim(ins, "box", mix(inner, (1, 1, 1), 0.4), (cx, cy, h - 0.32), (iw, idp, 0.05))
        c1, c2 = floor
        if c2 is None:
            prim(ins, "box", c1, (cx, cy, 0.025), (iw, idp, 0.05))
        else:
            nx, ny = int(round(iw)), int(round(idp))
            for i in range(nx):
                for j in range(ny):
                    prim(ins, "box", c1 if (i + j) % 2 == 0 else c2,
                         (cx - iw / 2 + (i + 0.5) * iw / nx, cy - idp / 2 + (j + 0.5) * idp / ny, 0.025),
                         (iw / nx, idp / ny, 0.05))
        self.interior_details(ins, name or "HOUSE", cx, cy, w, d, h, f, t, y_front, y_back, dw, fronts, win_hw, z0w, z1w, c1, c2, cfg)
        if gable:
            prim(r, "prism", gable, (cx, cy, h), (w + 0.8, d + 0.8, 1.8))
            prim(r, "box", mix(wall, (0, 0, 0), 0.3), (cx, cy, h - 0.05), (w + 0.3, d + 0.3, 0.1))
        else:
            prim(r, "box", mix(wall, (0.2, 0.2, 0.2), 0.4), (cx, cy, h - 0.08), (w + 0.5, d + 0.5, 0.16))
            prim(r, "box", (0.4, 0.4, 0.42), (cx, cy, h + 0.03), (w, d, 0.06))
            # rooftop props (solid, so bears can walk around them)
            ax, ay = cx - w / 2 + 1.6, cy - f * (d / 2 - 1.4)
            self.block("box", (0.72, 0.74, 0.76), (ax, ay, h + 0.4), (1.3, 1.0, 0.8), WALL | CAMB)
            prim(r, "cyl", (0.2, 0.2, 0.22), (ax, ay, h + 0.8), (0.4, 0.4, 0.04))
            prim(r, "cyl", (0.5, 0.5, 0.55), (cx + w / 2 - 1.5, ay, h), (0.1, 0.1, 1.2))
            prim(r, "cyl", (0.3, 0.3, 0.3), (cx + w / 2 - 1.5, ay, h + 1.2), (0.16, 0.16, 0.08))
            self.roof_rails(cx, cy, w, d, h, stair_side)

        self.doors.append(Door(self, cx, y_front, f, dw, dh, doorcol))
        self.building_details(name, cx, cy, w, d, h, f, fy, x0, x1, wall, dw, dh, fronts, win_hw, z0w, z1w, gable, cfg)

        # ---- exterior decoration ----
        if name:
            prim(r, "box", (0.25, 0.18, 0.12), (cx, fy + f * 0.1, h - 0.6), (len(name) * 0.34 + 0.6, 0.12, 0.8))
            self.label(name, (cx, fy + f * 0.2, h - 0.8), 0.55, 0 if f == -1 else 180, (1, 0.95, 0.75, 1))
        if awning:
            n = 8
            for i in range(n):
                col = (0.85, 0.15, 0.15) if i % 2 == 0 else (0.95, 0.95, 0.95)
                prim(r, "box", col, (cx - 3 + (i + 0.5) * 6 / n, fy + f * 0.7, 2.6), (6 / n, 1.4, 0.08),
                     (0, f * 12, 0))
        for c in fronts:  # window flower boxes
            prim(r, "box", (0.5, 0.3, 0.18), (c, fy + f * 0.28, z0w - 0.15), (2 * win_hw + 0.2, 0.36, 0.3))
            for k in range(5):
                fx = c - win_hw + (k + 0.5) * (2 * win_hw / 5)
                prim(r, "sphere", (0.2, 0.55, 0.25), (fx, fy + f * 0.28, z0w + 0.08), (0.1, 0.1, 0.08))
                prim(r, "sphere", random.choice(FLOWERS), (fx, fy + f * 0.28, z0w + 0.2), (0.07, 0.07, 0.07))
        for s in (-1, 1):  # bushes by the entrance
            bx, by = cx + s * (dw / 2 + 0.9), fy + f * 0.6
            prim(r, "sphere", (0.2, 0.5, 0.22), (bx, by, 0.4), (0.5, 0.5, 0.45))
            prim(r, "sphere", (0.25, 0.58, 0.27), (bx + 0.2, by, 0.55), (0.35, 0.35, 0.3))
        prim(r, "box", (0.7, 0.68, 0.64), (cx, fy + f * 0.4, 0.04), (dw + 0.6, 0.8, 0.08))  # door mat

        self.rects.append((x0 - 3, x1 + 3, cy - d / 2 - 3, cy + d / 2 + 3))
        self.buildings.append((name or "House", cx, cy, w, d, h))

        # stairs up to the roof
        if stair_side:
            run, rise, sx = 0.7, h / steps, stair_side
            for i in range(1, steps + 1):
                top = i * rise
                xc = cx + sx * (w / 2 + (steps - i + 0.5) * run)
                prim(r, "box", (0.62, 0.6, 0.58), (xc, cy, top / 2), (run, 2.0, top))
                self.solid((xc, cy, top / 2), (run / 2, 1.0, top / 2), FLOOR)
                for sy in (-1.05, 1.05):  # stair side rails: stepped, and solid
                    prim(r, "box", (0.45, 0.47, 0.52), (xc, cy + sy, top + 0.5), (0.08, 0.08, 1.0))
                    prim(r, "box", (0.82, 0.84, 0.88), (xc, cy + sy, top + 1.0), (run, 0.07, 0.07))
                    prim(r, "box", (0.82, 0.84, 0.88), (xc, cy + sy, top + 0.5), (run, 0.05, 0.05))
                    self.solid((xc, cy + sy, (top + 1.2) / 2), (run / 2, 0.06, (top + 1.2) / 2), WALL)
            ext = steps * run + 1
            self.rects.append((min(cx + sx * w / 2, cx + sx * (w / 2 + ext)) - 1,
                               max(cx + sx * w / 2, cx + sx * (w / 2 + ext)) + 1, cy - 4, cy + 4))
        if hall:
            self.hall_exterior(cx, cy, w, d, h, fy)
        if gable:
            prim(r, "box", (0.55, 0.3, 0.25), (cx + 1.8, cy - f * 0.5, h + 1.8), (0.7, 0.7, 1.6))
            for i in range(-4, 5):  # picket fence
                prim(r, "box", (0.97, 0.97, 0.95), (cx + i * 1.0, cy + f * 5, 0.4), (0.18, 0.05, 0.8))
            self.solid((cx, cy + f * 5, 0.5), (4.6, 0.1, 0.5), WALL)
            prim(r, "box", (0.97, 0.97, 0.95), (cx, cy + f * 5, 0.55), (9, 0.06, 0.08))
            self.rects.append((cx - 6, cx + 6, cy - 6.5, cy + 6.5))

        # ---- interior ----
        room = Room(self, ins, cx, cy, w, d, h, f, t)
        if furnish:
            furnish(room)
        if cfg.get("clock") is not None:
            room.wall_clock(0, cfg["clock"])
        ins.setLight(self.warm_np)
        ins.flattenStrong()

    def roof_rails(self, cx, cy, w, d, h, stair_side):
        """Safety railing around a flat roof (solid, so nobody can fall off).
        An opening is left where the outside stairs reach the roof."""
        r = self.world
        inset = 0.25
        xa, xb = cx - w / 2 + inset, cx + w / 2 - inset
        ya, yb = cy - d / 2 + inset, cy + d / 2 - inset
        metal, post = (0.82, 0.84, 0.88), (0.45, 0.47, 0.52)
        gap = 1.35  # half-width of the stair opening

        def run(axis, fixed, a0, a1):
            """Build one straight railing section.

            Args:
                axis: "x" or "y", the direction the section runs along.
                fixed: the constant coordinate of the section on the other axis.
                a0, a1: start and end coordinate along the section.
            """
            if a1 - a0 < 0.1:
                return
            m, L = (a0 + a1) / 2, a1 - a0
            n = max(1, int(L / 1.5))
            for i in range(n + 1):  # posts
                a = a0 + L * i / n
                pos = (a, fixed, h + 0.55) if axis == "x" else (fixed, a, h + 0.55)
                prim(r, "box", post, pos, (0.1, 0.1, 1.1))
            for z, th in ((h + 1.08, 0.09), (h + 0.55, 0.05), (h + 0.2, 0.05)):
                ctr = (m, fixed, z) if axis == "x" else (fixed, m, z)
                size = (L, th, th) if axis == "x" else (th, L, th)
                prim(r, "box", metal, ctr, size)
            ctr = (m, fixed, h + 0.65) if axis == "x" else (fixed, m, h + 0.65)
            half = (L / 2, 0.1, 0.65) if axis == "x" else (0.1, L / 2, 0.65)
            self.solid(ctr, half, WALL)

        run("x", ya, xa, xb)
        run("x", yb, xa, xb)
        for sx in (-1, 1):
            fixed = cx + sx * (w / 2 - inset)
            if stair_side == sx:  # leave a gap for the stairs
                run("y", fixed, ya, cy - gap)
                run("y", fixed, cy + gap, yb)
            else:
                run("y", fixed, ya, yb)

    def hall_exterior(self, cx, cy, w, d, h, fy):
        """Add the Town Hall's special exterior features.

        These are the clock tower on the roof (with solid base, red cone roof and
        clock face), two columns, a portico beam, upper windows and three entrance
        steps that the player can walk up.

        Args:
            cx, cy, w, d, h: building centre, size, height.
            fy: world Y of the front wall.
        """
        r = self.world
        self.block("box", (0.8, 0.77, 0.7), (cx, cy + 1, h + 1.8), (2.6, 2.6, 3.6), WALL | CAMB)
        prim(r, "cone", (0.55, 0.2, 0.2), (cx, cy + 1, h + 3.6), (1.9, 1.9, 1.8))
        prim(r, "cyl", (0.98, 0.97, 0.9), (cx, cy + 1 - 1.32, h + 2.1), (0.8, 0.8, 0.1), (0, 90, 0))
        prim(r, "box", (0.1, 0.1, 0.1), (cx, cy + 1 - 1.4, h + 2.1), (0.06, 0.04, 0.5))
        prim(r, "box", (0.1, 0.1, 0.1), (cx + 0.2, cy + 1 - 1.4, h + 2.1), (0.4, 0.04, 0.06))
        for s in (-1, 1):
            prim(r, "cyl", (0.95, 0.93, 0.88), (cx + s * 1.9, fy - 0.8, 0), (0.25, 0.25, 3.4))
            self.solid((cx + s * 1.9, fy - 0.8, 1.7), (0.25, 0.25, 1.7), WALL)
            for z in (4.0,):
                glass = prim(r, "box", (0.6, 0.82, 0.95), (cx + s * 2.7, fy - 0.05, z), (1.2, 0.14, 1.2))
                glassify(glass, 0.6)
        prim(r, "box", (0.9, 0.88, 0.82), (cx, fy - 0.8, 3.5), (4.6, 1.4, 0.3))
        for i in range(3):
            top = 0.18 * (i + 1)
            c = (cx, fy - 1.4 - (2 - i) * 0.6, top / 2)
            prim(r, "box", (0.7, 0.68, 0.64), c, (4.6, 0.6, top))
            self.solid(c, (2.3, 0.3, top / 2), FLOOR)
        self.rects.append((-8, 8, 22, 38))

    # ---- interiors ------------------------------------------------------
    def furnish_library(self, r):
        """Fill the Library: bookshelves on three walls, reading tables with chairs, a
        rug, the librarian's desk, a globe, armchair, plants, picture frames, lamps,
        two librarians and one seated reader.
        """
        iw, dp = r.iw, r.idp
        for lx in (-5.2, -2.6, 0, 2.6, 5.2):
            r.shelf(lx, dp - 0.25, 2.4, "x", 1, BOOKS)
        r.shelf(-iw / 2 + 0.25, 6.2, 4.4, "y", -1, BOOKS)
        r.shelf(iw / 2 - 0.25, 6.2, 4.4, "y", 1, BOOKS)
        r.rug(0, 5.0, 5.6, 4.0, (0.6, 0.14, 0.18))
        for i, (sx, su) in enumerate(((-1.3, 3.7), (1.3, 3.7), (-1.3, 5.7), (1.3, 5.7))):   # children's jigsaw corner
            self.add_puzzle_station(r, sx, su, i)
        r.counter(3.5, 2.2, 3.4, 0.9)
        r.box((0.15, 0.15, 0.17), 3.0, 2.2, 1.06, 0.55, 0.06, 0.4)
        for i in range(3):
            r.box(random.choice(BOOKS), 4.3, 2.2, 1.06 + i * 0.07, 0.4, 0.3, 0.07)
        r.sph(GOLD, 2.3, 1.9, 1.12, 0.05)
        r.staff("librarian", 3.5, 3.5, r.face(), glasses=True, fur=(0.8, 0.6, 0.4), scarf=(0.5, 0.2, 0.6),
                apron=None)
        r.staff("librarian", -0.8, 7.4, r.away(), glasses=True, fur=(0.9, 0.88, 0.8), scarf=(0.2, 0.5, 0.7))
        for tx, tu in ((-3.6, 5.2), (3.8, 6.4)):
            r.rect_table(tx, tu, 2.0, 1.0)
            r.chair(tx, tu - 1.2, (0, -r.f))
            r.chair(tx, tu + 1.2, (0, r.f))
        r.staff("customer", -3.6, 4.0, r.hdg(0, -r.f), sit=True, fur=(0.55, 0.35, 0.3))
        r.armchair(-5.5, 1.3, (0.2, 0.45, 0.3))
        r.cyl((0.2, 0.2, 0.2), -4.5, 0.7, 0, 0.05, 0.05, 1.5)
        r.glow((1.0, 0.92, 0.65), -4.5, 0.7, 1.6, 0.2)
        r.cyl(DWOOD, -5.5, 3.2, 0, 0.25, 0.25, 0.05)
        r.cyl(DWOOD, -5.5, 3.2, 0.05, 0.05, 0.05, 0.8, WALL)
        r.sph((0.2, 0.5, 0.8), -5.5, 3.2, 1.1, 0.3)
        r.plant(-6.1, 0.5)
        r.plant(6.1, 0.5)
        for lx in (-4, 0, 4):
            r.lamp(lx, 5.0)
        for u in (2.0, 3.6):
            r.box(GOLD, -iw / 2 + 0.04, u + 3.2 if False else u, 1.6, 0.05, 1.0, 0.8)
            r.box((0.3, 0.45, 0.6), -iw / 2 + 0.07, u, 1.7, 0.03, 0.8, 0.6)

    def furnish_store(self, r):
        """Fill the General Store: goods shelves, two aisle gondolas, a produce crate area,
        barrels, sacks, a sales counter with cash register, lamps, the shopkeeper and a
        stock clerk.
        """
        iw, dp = r.iw, r.idp
        for lx in (-4.4, -2.2, 0, 2.2, 4.4):
            r.shelf(lx, dp - 0.25, 2.2, "x", 1, GOODS, levels=3, height=2.2)
        r.shelf(-iw / 2 + 0.25, 4.8, 4.0, "y", -1, GOODS, levels=3, height=2.2)
        r.shelf(iw / 2 - 0.25, 6.0, 3.6, "y", 1, GOODS, levels=3, height=2.2)
        for lx in (-2.0, 1.4):
            r.box((0.85, 0.8, 0.7), lx, 4.4, 0, 0.7, 3.0, 1.2, WALL)
            for i in range(6):
                r.box(random.choice(GOODS), lx, 3.2 + i * 0.5, 1.2, 0.5, 0.35, 0.3)
        r.rug(0, 3.0, 1.6, 5.5, (0.7, 0.35, 0.2))
        r.counter(3.6, 2.0, 3.2, 0.9)
        r.box((0.2, 0.2, 0.22), 3.0, 2.0, 1.06, 0.5, 0.4, 0.25)
        r.box((0.4, 0.9, 0.5), 3.0, 1.85, 1.31, 0.3, 0.02, 0.15)
        for i in range(3):
            r.sph(random.choice(GOODS), 4.2 + i * 0.2, 2.0, 1.18, 0.09)
        for k in range(2):  # produce crates
            r.box((0.65, 0.5, 0.3), -4.5 + k * 1.3, 1.1, 0, 1.1, 0.8, 0.45, WALL | FLOOR)
            for i in range(6):
                r.sph(random.choice(((0.85, 0.15, 0.15), (0.95, 0.55, 0.1), (0.4, 0.7, 0.2))),
                      -4.9 + k * 1.3 + (i % 3) * 0.35, 0.9 + (i // 3) * 0.4, 0.55, 0.12)
        for lx, u in ((4.6, 7.9), (4.0, 7.4)):
            r.cyl((0.45, 0.3, 0.15), lx, u, 0, 0.4, 0.4, 0.9, WALL)
            r.cyl((0.2, 0.15, 0.1), lx, u, 0.2, 0.41, 0.41, 0.05)
            r.cyl((0.2, 0.15, 0.1), lx, u, 0.65, 0.41, 0.41, 0.05)
        for i, (lx, u) in enumerate(((-4.9, 7.6), (-4.4, 7.9), (-4.0, 7.4))):
            r.sph((0.85, 0.78, 0.6), lx, u, 0.3, 0.35, 0.3, 0.3)
        r.staff("shopkeeper", 3.6, 3.2, r.face(), apron=(0.25, 0.45, 0.75), fur=(0.85, 0.65, 0.35), scarf=(0.9, 0.3, 0.2))
        r.staff("shopkeeper", -0.4, 7.0, r.away(), hat="cap", apron=(0.3, 0.6, 0.3), fur=(0.6, 0.4, 0.28))
        for lx, u in ((-2, 3), (2, 3), (0, 6)):
            r.lamp(lx, u)

    def furnish_cafe(self, r):
        """Fill the Cafe: a back shelf with cups, a counter with espresso machine and
        pastry display, four round tables with chairs, two seated customers, a barista
        in a chef's hat, a waiter, plants, a chalk menu board and lamps.
        """
        dp = r.idp
        r.shelf(-1.0, dp - 0.25, 4.4, "x", 1, GOODS, levels=3, height=2.0)
        r.counter(-1.0, 5.5, 5.0, 0.8, col=(0.45, 0.28, 0.16))
        r.box((0.75, 0.77, 0.8), -2.6, 5.5, 1.06, 0.7, 0.45, 0.45)
        r.cyl((0.2, 0.2, 0.2), -2.6, 5.5, 1.51, 0.12, 0.12, 0.08)
        g = r.box((0.8, 0.92, 1.0), 0.4, 5.5, 1.06, 1.4, 0.6, 0.5)
        glassify(g, 0.35)
        for i in range(5):
            r.sph(random.choice(((0.95, 0.6, 0.7), (0.55, 0.32, 0.18), (0.95, 0.85, 0.5))),
                  0.0 + i * 0.2, 5.5, 1.2, 0.08)
        for tx, tu in ((-2.6, 1.8), (2.6, 1.8), (-2.6, 3.9), (2.6, 3.9)):
            r.round_table(tx, tu)
            r.chair(tx - 0.95, tu, (1, 0), (0.7, 0.3, 0.25))
            r.chair(tx + 0.95, tu, (-1, 0), (0.7, 0.3, 0.25))
        r.staff("customer", -3.55, 1.8, r.hdg(1, 0), sit=True, fur=(0.92, 0.85, 0.72))
        r.staff("customer", 3.55, 3.9, r.hdg(-1, 0), sit=True, fur=(0.62, 0.62, 0.65))
        r.staff("barista", -1.0, 6.65, r.face(), hat="chef", apron=(0.97, 0.97, 0.95), fur=(0.85, 0.5, 0.25))
        r.staff("waiter", 3.2, 5.6, r.face(), apron=(0.8, 0.2, 0.25), fur=(0.45, 0.3, 0.2), scarf=(0.95, 0.75, 0.1))
        r.plant(-3.8, 0.6)
        r.plant(3.8, 0.6)
        r.box((0.12, 0.2, 0.15), r.iw / 2 - 0.03, 5.0, 1.4, 0.04, 1.8, 1.0)       # chalk menu board
        for k in range(4):
            r.box((0.95, 0.95, 0.9), r.iw / 2 - 0.06, 5.0, 1.65 + k * 0.17, 0.02, 1.4 - 0.2 * (k % 2), 0.04)
        for lx, u in ((-2.6, 2.8), (2.6, 2.8), (0, 5.0)):
            r.lamp(lx, u, 0.5)

    def furnish_post(self, r):
        """Fill the Post Office: a service counter with glass partitions and side blocks,
        a wall of brass post boxes, parcel stacks, a mailbox, queue posts, a waiting
        bench with a seated customer, two clerks with postal caps, a plant and lamps.
        """
        iw, dp = r.iw, r.idp
        r.counter(0, 4.0, 6.6, 0.9, col=(0.3, 0.34, 0.45))
        for s in (-1, 1):
            r.box((0.3, 0.34, 0.45), s * 4.0, 4.0, 0, 1.4, 0.9, 1.05, WALL)
        for lx in (-2.2, 0, 2.2):
            g = r.box((0.7, 0.88, 1.0), lx, 4.0, 1.06, 1.8, 0.04, 1.2)
            glassify(g, 0.3)
            r.box((0.2, 0.2, 0.2), lx + 0.4, 3.7, 1.06, 0.4, 0.3, 0.25)
        for row in range(3):
            for col in range(9):
                r.box(mix((0.75, 0.6, 0.25), (0.9, 0.8, 0.4), (row + col) % 2), -4.0 + col * 1.0,
                      dp - 0.06, 0.9 + row * 0.55, 0.8, 0.08, 0.45)
        for i in range(3):
            r.box((0.7, 0.55, 0.35), -3.9 + i * 0.1, 6.7 - i * 0.15, 0.0 + i * 0.4, 0.7, 0.6, 0.4, WALL)
        r.box((0.7, 0.55, 0.35), 3.6, 6.8, 0, 0.8, 0.7, 0.5, WALL)
        r.box((0.7, 0.55, 0.35), 3.6, 6.8, 0.5, 0.6, 0.5, 0.4)
        r.staff("postal", -2.2, 5.2, r.face(), hat="cap", fur=(0.62, 0.42, 0.25), scarf=(0.15, 0.4, 0.85))
        r.staff("postal", 2.2, 5.2, r.face(), hat="cap", glasses=True, fur=(0.95, 0.93, 0.9), scarf=(0.9, 0.2, 0.2))
        r.box((0.15, 0.3, 0.7), 3.6, 1.4, 0, 0.7, 0.6, 1.3, WALL)                       # blue mailbox
        r.box((0.9, 0.9, 0.9), 3.6, 1.12, 1.0, 0.4, 0.02, 0.15)
        r.bench(-iw / 2 + 0.5, 1.8, 2.2, -1)
        r.staff("customer", -iw / 2 + 0.6, 1.8, r.hdg(1, 0), sit=True, fur=(0.85, 0.5, 0.25))
        for u in (1.6, 2.6):
            r.cyl((0.15, 0.15, 0.17), -1.2 if u < 2 else 1.2, 2.2, 0, 0.06, 0.06, 0.9, WALL)
        r.box((0.8, 0.1, 0.12), 0, 2.2, 0.8, 2.4, 0.03, 0.03)
        r.plant(-4.2, 6.7)
        for lx in (-2.5, 2.5):
            r.lamp(lx, 2.2)

    def furnish_hall(self, r):
        """Fill the Town Hall: red carpet, reception desk with receptionist, the mayor's
        desk with the mayor (top hat and sash), two flags, benches with a seated visitor,
        three portraits of famous bears, a chandelier and plants.
        """
        iw, dp = r.iw, r.idp
        r.rug(0, 3.4, 2.0, 6.2, (0.65, 0.1, 0.15))
        r.counter(-2.4, 2.3, 2.4, 0.9, col=(0.4, 0.25, 0.14))
        r.box((0.15, 0.15, 0.17), -2.4, 2.3, 1.06, 0.5, 0.06, 0.38)
        r.staff("receptionist", -2.4, 3.3, r.face(), glasses=True, fur=(0.92, 0.85, 0.72), scarf=(0.2, 0.55, 0.7))
        r.counter(0, 5.4, 3.0, 1.0, col=(0.3, 0.18, 0.1), top=(0.2, 0.3, 0.2))
        r.box((0.9, 0.9, 0.85), -0.8, 5.4, 1.06, 0.3, 0.4, 0.03)
        r.box(GOLD, 0.8, 5.4, 1.06, 0.4, 0.15, 0.1)
        r.staff("mayor", 0, 6.6, r.face(), hat="top", sash=(0.85, 0.15, 0.2), fur=(0.55, 0.35, 0.3),
                scarf=(0.95, 0.75, 0.1))
        for s, col in ((-1, (0.15, 0.3, 0.8)), (1, (0.15, 0.3, 0.8))):   # both Town Hall flags are blue
            r.cyl((0.6, 0.6, 0.6), s * 3.1, 6.9, 0, 0.04, 0.04, 2.8, WALL)
            r.box(col, s * 3.1 - s * 0.35, 6.9, 1.9, 0.7, 0.03, 0.8) if False else r.box(col, s * 3.1, 6.9 - 0.35, 1.9, 0.03, 0.7, 0.8)
            r.sph(GOLD, s * 3.1, 6.9, 2.9, 0.07)
        for u in (2.5, 4.4):
            r.bench(iw / 2 - 0.45, u, 1.6, 1)
        r.staff("customer", iw / 2 - 0.5, 4.4, r.hdg(-1, 0), sit=True, fur=(0.62, 0.62, 0.65))
        for lx in (-2.2, 0, 2.2):  # portraits of famous bears
            r.box(GOLD, lx, dp - 0.05, 2.0, 1.1, 0.05, 1.4)
            r.box((0.4, 0.5, 0.65), lx, dp - 0.09, 2.08, 0.95, 0.03, 1.25)
            r.sph(random.choice(FURS), lx, dp - 0.15, 2.6, 0.28, 0.06, 0.26)
            for s in (-1, 1):
                r.sph(random.choice(FURS), lx + s * 0.2, dp - 0.15, 2.95, 0.1, 0.04, 0.12)
            r.sph(random.choice(FURS), lx, dp - 0.15, 2.15, 0.35, 0.06, 0.3)
        r.cyl(GOLD, 0, 3.7, 3.6, 0.7, 0.7, 0.06)
        r.cyl((0.2, 0.2, 0.2), 0, 3.7, 3.66, 0.02, 0.02, 0.7)
        for k in range(6):
            a = k * math.pi / 3
            r.glow((1.0, 0.92, 0.6), 0.7 * math.cos(a), 3.7 + 0.7 * math.sin(a), 3.75, 0.09)
        r.plant(-3.2, 0.6)
        r.plant(3.2, 0.6)

    def furnish_house_a(self, r):
        """Furnish the west house: bed with pillows and blanket, nightstand with lamp,
        small dining table with chairs, stone fireplace with glowing fire, rug, lamp
        and a bear resident wearing glasses.
        """
        r.rug(0, 2.8, 2.6, 1.8, (0.3, 0.5, 0.6))
        r.box((0.5, 0.35, 0.2), -1.7, 4.2, 0, 1.6, 2.0, 0.4, WALL | FLOOR)
        r.box((0.9, 0.9, 0.95), -1.7, 4.2, 0.4, 1.5, 1.9, 0.2)
        r.box((0.8, 0.25, 0.3), -1.7, 4.8, 0.6, 1.5, 1.0, 0.08)
        r.box((1, 1, 1), -1.7, 3.5, 0.6, 1.1, 0.3, 0.12)
        r.box(DWOOD, -0.6, 5.0, 0, 0.5, 0.5, 0.5, WALL)
        r.glow((1.0, 0.9, 0.6), -0.6, 5.0, 0.7, 0.14)
        r.round_table(1.5, 2.2, 0.5)
        r.chair(1.5, 1.3, (0, -r.f))
        r.chair(1.5, 3.1, (0, r.f))
        r.box((0.45, 0.4, 0.35), 2.3, 4.5, 0, 0.5, 1.6, 1.4, WALL)                  # stone fireplace
        r.box((0.1, 0.07, 0.05), 2.05, 4.5, 0.1, 0.05, 0.9, 0.7)
        r.glow((1.0, 0.5, 0.1), 2.0, 4.5, 0.3, 0.2)
        r.staff("resident", 0.2, 3.9, r.face(), glasses=True, fur=(0.82, 0.58, 0.32), scarf=(0.6, 0.25, 0.75))
        r.lamp(0, 2.7, 0.4)

    def furnish_house_b(self, r):
        """Furnish the east house: kitchen counter with stove, sofa with cushion, writing
        table, bookcase, plant, rug, lamp and a bear resident in a chef's hat.
        """
        r.rug(0, 3.0, 2.4, 2.0, (0.65, 0.3, 0.2))
        r.counter(1.6, 4.9, 1.8, 0.7, col=(0.85, 0.85, 0.8), top=(0.4, 0.4, 0.45))    # kitchen
        r.box((0.2, 0.2, 0.2), 1.6, 4.9, 1.06, 0.6, 0.5, 0.05)
        r.cyl((0.6, 0.6, 0.65), 0.9, 4.9, 1.06, 0.15, 0.15, 0.2)
        r.box((0.5, 0.33, 0.55), -1.9, 3.8, 0, 0.9, 2.2, 0.42, WALL | FLOOR)           # sofa
        r.box((0.5, 0.33, 0.55), -2.3, 3.8, 0.4, 0.2, 2.2, 0.5)
        r.box((0.9, 0.7, 0.3), -1.9, 3.1, 0.42, 0.4, 0.5, 0.12)
        r.rect_table(0, 1.9, 1.0, 0.8)
        r.chair(0, 1.1 - 0.05, (0, -r.f))
        r.plant(2.2, 0.6)
        r.box(DWOOD, -2.3, 1.2, 0, 0.45, 1.0, 1.6, WALL)                            # small bookcase
        for k in range(3):
            r.box(random.choice(BOOKS), -2.0, 1.2, 0.2 + k * 0.45, 0.04, 0.8, 0.3)
        r.staff("resident", 0.8, 3.6, r.face(), apron=(0.95, 0.75, 0.2), hat="chef", fur=(0.95, 0.93, 0.9),
                scarf=(0.3, 0.6, 0.9))
        r.lamp(0, 2.7, 0.4)

    # ---- outdoor scenery -----------------------------------------------
    def fountain(self):
        """Build the square stone fountain in the middle of the crossroads.

        It has a rim you can jump onto, a water surface, eight water jets, a central
        pillar with a water sphere on top, and solid colliders.
        """
        r = self.world
        self.block("box", (0.7, 0.7, 0.72), (0, 0, 0.35), (4.4, 4.4, 0.7), WALL | FLOOR | CAMB)
        for i in range(8):                                                       # tiled pool floor
            for j in range(8):
                prim(r, "box", (0.45, 0.75, 0.85) if (i + j) % 2 == 0 else (0.35, 0.62, 0.78),
                     (-1.6625 + i * 0.475, -1.6625 + j * 0.475, 0.703), (0.47, 0.47, 0.006))
        for k, (sz_, col, a) in enumerate(((3.8, (0.3, 0.7, 0.85), 0.55), (2.9, (0.2, 0.6, 0.8), 0.45),
                                          (1.9, (0.12, 0.5, 0.75), 0.4))):          # water graded from pale rim to deep centre
            wv = glassify(prim(r, "box", col, (0, 0, 0.722 + k * 0.004), (sz_, sz_, 0.02)), a)
            wv.setDepthWrite(False)
        for sg in (-1, 1):                                                       # foam along the edges
            glassify(prim(r, "box", (1, 1, 1), (sg * 1.85, 0, 0.735), (0.1, 3.7, 0.01)), 0.5).setDepthWrite(False)
            glassify(prim(r, "box", (1, 1, 1), (0, sg * 1.85, 0.735), (3.7, 0.1, 0.01)), 0.5).setDepthWrite(False)
        for s in (-1, 1):
            prim(r, "box", (0.78, 0.78, 0.8), (s * 2.2, 0, 0.8), (0.3, 4.6, 0.2))
            prim(r, "box", (0.78, 0.78, 0.8), (0, s * 2.2, 0.8), (4.6, 0.3, 0.2))
        self.block("box", (0.78, 0.78, 0.8), (0, 0, 1.7), (0.6, 0.6, 2.0), WALL | CAMB)
        prim(r, "sphere", (0.7, 0.85, 1.0), (0, 0, 2.9), (0.5, 0.5, 0.35))
        for a in range(8):  # water jets
            an = a * math.pi / 4
            prim(r, "cyl", (0.55, 0.55, 0.58), (math.cos(an) * 0.9, math.sin(an) * 0.9, 0.72), (0.05, 0.05, 0.28))
            prim(r, "sphere", GOLD, (math.cos(an) * 0.9, math.sin(an) * 0.9, 1.0), (0.055, 0.055, 0.04))
        self.rects.append((-5, 5, -5, 5))

    def street_furniture(self):
        """Place lamp posts, benches with trash cans, fire hydrants, a mailbox and the
        street-name signpost along the roads.  Benches are step-on-able; the rest is solid.
        """
        r = self.world
        for x in (-36, -24, -12, 12, 24, 36):
            for y in (-4.3, 4.3):
                prim(r, "cyl", (0.15, 0.15, 0.17), (x, y, 0), (0.07, 0.07, 3.4))
                prim(r, "box", (0.15, 0.15, 0.17), (x, y * 0.93, 3.4), (0.1, 0.5, 0.06))
                prim(r, "sphere", (1.0, 0.92, 0.6), (x, y * 0.85, 3.5), (0.22, 0.22, 0.22)).setLightOff()
                lh = glassify(prim(r, "sphere", (1.0, 0.92, 0.6), (x, y * 0.85, 3.5), (0.65, 0.65, 0.65)), 0.14)
                lh.setLightOff()
                lh.setDepthWrite(False)
                self.solid((x, y, 1.7), (0.1, 0.1, 1.7), WALL)
        for x in (-30, -14, 14, 30):
            for y in (-7.5, 7.5):
                f = -1 if y > 0 else 1
                prim(r, "box", (0.55, 0.35, 0.2), (x, y, 0.43), (1.6, 0.5, 0.08))
                prim(r, "box", (0.55, 0.35, 0.2), (x, y - f * 0.22, 0.75), (1.6, 0.07, 0.5))
                for s in (-0.7, 0.7):
                    prim(r, "box", (0.2, 0.2, 0.2), (x + s, y, 0.2), (0.08, 0.4, 0.4))
                self.solid((x, y, 0.23), (0.8, 0.25, 0.23), FLOOR)
                # trash can next to each bench
                prim(r, "cyl", (0.3, 0.4, 0.35), (x + 1.4, y, 0), (0.25, 0.25, 0.7))
                prim(r, "cyl", (0.2, 0.25, 0.22), (x + 1.4, y, 0.7), (0.27, 0.27, 0.05))
                self.solid((x + 1.4, y, 0.38), (0.25, 0.25, 0.38), WALL)
        for hx, hy in ((9.5, 4.5), (-9.5, -4.5), (-20, 4.5), (22, -4.5)):  # fire hydrants
            prim(r, "cyl", (0.8, 0.1, 0.1), (hx, hy, 0), (0.15, 0.15, 0.55))
            prim(r, "sphere", (0.8, 0.1, 0.1), (hx, hy, 0.6), (0.17, 0.17, 0.12))
            prim(r, "box", (0.8, 0.1, 0.1), (hx, hy, 0.4), (0.4, 0.1, 0.1))
            self.solid((hx, hy, 0.35), (0.18, 0.18, 0.35), WALL)
        # mailbox
        prim(r, "box", (0.2, 0.2, 0.22), (-4.7, 7.4, 0.5), (0.08, 0.08, 1.0))
        prim(r, "box", (0.15, 0.3, 0.75), (-4.7, 7.4, 1.1), (0.45, 0.35, 0.3))
        prim(r, "box", (0.9, 0.2, 0.2), (-4.46, 7.4, 1.3), (0.03, 0.03, 0.2))
        self.solid((-4.7, 7.4, 0.6), (0.25, 0.2, 0.6), WALL)
        # sign post at the crossroads
        prim(r, "cyl", (0.3, 0.3, 0.3), (4.6, 4.6, 0), (0.06, 0.06, 3.0))
        self.solid((4.6, 4.6, 1.5), (0.1, 0.1, 1.5), WALL)
        for z, text, h in ((2.7, "MAIN STREET", 0), (2.3, "BEAR LANE", 90)):
            prim(r, "box", (0.2, 0.35, 0.65), (4.6, 4.6, z), (1.9, 0.05, 0.3) if h == 0 else (0.05, 1.9, 0.3))
            for side in (-1, 1):
                off = (0, side * 0.04, 0) if h == 0 else (side * 0.04, 0, 0)
                hh = h + (0 if side == -1 else 180)
                self.label(text, (4.6 + off[0], 4.6 + off[1], z - 0.07), 0.22, hh)

    def flowerbed(self, x, y, w, d):
        """Build a raised flowerbed full of stems and coloured blossoms.

        Args:
            x, y: centre; w, d: width and depth.  The bed is solid and can be jumped on.
        """
        r = self.world
        self.block("box", (0.35, 0.22, 0.12), (x, y, 0.15), (w, d, 0.3), WALL | FLOOR)
        for _ in range(int(w * d * 3)):
            fx, fy = x + random.uniform(-w / 2 + 0.2, w / 2 - 0.2), y + random.uniform(-d / 2 + 0.2, d / 2 - 0.2)
            prim(r, "cyl", (0.2, 0.55, 0.25), (fx, fy, 0.3), (0.015, 0.015, 0.25))
            prim(r, "sphere", random.choice(FLOWERS), (fx, fy, 0.58), (0.08, 0.08, 0.08))
        self.rects.append((x - w / 2 - 0.5, x + w / 2 + 0.5, y - d / 2 - 0.5, y + d / 2 + 0.5))

    def plaza_details(self):
        """Decorate the plaza in front of the Town Hall: the stone teddy statue
        ("Founder Bear") on a pedestal, three flowerbeds, the flag pole, and a fruit
        stall with a striped canopy, fruit and a vendor bear.
        """
        r = self.world
        # stone teddy statue on a pedestal
        self.block("box", (0.62, 0.6, 0.58), (-9.5, 23, 0.55), (1.6, 1.6, 1.0), WALL | FLOOR)
        prim(r, "box", (0.7, 0.68, 0.65), (-9.5, 23, 1.07), (1.9, 1.9, 0.14))
        stone = Bear(self.render, (0.72, 0.72, 0.74), (0.5, 0.5, 0.55))
        stone.root.setPos(-9.5, 23, 1.14)
        stone.root.setScale(1.3)
        stone.root.setH(180)
        stone.animate(0, 0, wave=False)      # both arms hang relaxed at the sides
        self.label("FOUNDER BEAR", (-9.5, 22.1, 0.7), 0.2, 0, (0.15, 0.15, 0.15, 1))
        self.solid((-9.5, 23, 2.0), (0.4, 0.4, 1.0), WALL)
        self.rects.append((-12, -7, 20.5, 25.5))
        self.flowerbed(9.5, 23, 3.6, 2.4)
        self.flowerbed(9.5, 19.5, 3.0, 2.0)
        self.flowerbed(-9.5, 19.2, 3.0, 2.0)
        # flag pole
        prim(r, "cyl", (0.8, 0.8, 0.8), (6.8, 27, 0), (0.06, 0.06, 6.5))
        prim(r, "box", (0.15, 0.3, 0.8), (7.5, 27, 5.8), (1.4, 0.03, 0.8))      # blue Town Hall flag
        prim(r, "sphere", GOLD, (6.8, 27, 6.5), (0.1, 0.1, 0.1))
        self.solid((6.8, 27, 3), (0.1, 0.1, 3), WALL)
        # fruit stall with a vendor bear
        sx, sy = -13.5, 21.5
        self.block("box", (0.55, 0.35, 0.2), (sx, sy, 0.5), (2.6, 1.0, 1.0), WALL | FLOOR)
        for i in range(10):
            col = random.choice(((0.85, 0.15, 0.15), (0.95, 0.55, 0.1), (0.4, 0.7, 0.2), (0.95, 0.85, 0.2)))
            prim(r, "sphere", col, (sx - 1.0 + (i % 5) * 0.5, sy - 0.2 + (i // 5) * 0.4, 1.12), (0.12, 0.12, 0.12))
        for px in (-1.4, 1.4):
            for py in (-0.6, 0.9):
                prim(r, "cyl", DWOOD, (sx + px, sy + py, 0), (0.05, 0.05, 2.5))
        for i in range(8):
            col = (0.2, 0.6, 0.3) if i % 2 == 0 else (0.95, 0.95, 0.9)
            prim(r, "box", col, (sx - 1.5 + (i + 0.5) * 3.0 / 8, sy + 0.15, 2.55), (3.0 / 8, 1.9, 0.07), (0, 8, 0))
        self.label("FRUIT", (sx, sy - 0.62, 1.55), 0.3, 0, (0.95, 0.9, 0.7, 1))
        self.add_staff(sx, sy + 1.0, GZ, 180, role="vendor", apron=(0.2, 0.6, 0.3), fur=(0.85, 0.65, 0.35), scarf=(0.95, 0.5, 0.2))
        self.rects.append((sx - 3, sx + 3, sy - 2, sy + 3))

    def pond(self, x, y):
        """Build a pond with a muddy bank, rocks, lily pads, reeds and a small wooden
        jetty.  A collider keeps bears out of the water.

        Args:
            x, y: centre of the pond.
        """
        r = self.world
        self.pond_pos = (x, y)
        prim(r, "cyl", (0.3, 0.6, 0.6), (x, y, 0.0), (4.2, 3.0, 0.07))
        for k, (rx, ry, col, a) in enumerate(((4.1, 2.95, (0.35, 0.65, 0.62), 0.9), (3.5, 2.5, (0.25, 0.55, 0.66), 0.8),
                                             (2.7, 1.9, (0.17, 0.43, 0.6), 0.75), (1.8, 1.3, (0.1, 0.3, 0.5), 0.7))):
            glassify(prim(r, "cyl", col, (x, y, 0.07 + k * 0.004), (rx, ry, 0.004)), a).setDepthWrite(False)   # shallow -> deep
        for _ in range(6):                                                     # sky reflection streaks
            sk = glassify(prim(r, "box", (0.85, 0.92, 1.0), (x + random.uniform(-2.5, 2.5), y + random.uniform(-1.5, 1.5), 0.0885),
                               (random.uniform(0.5, 1.4), 0.04, 0.002), (random.uniform(-10, 10), 0, 0)), 0.3)
            sk.setLightOff()
            sk.setDepthWrite(False)
        prim(r, "cyl", (0.42, 0.34, 0.22), (x, y, -0.02), (4.7, 3.5, 0.05))
        for i in range(14):
            a = i * 2 * math.pi / 14
            prim(r, "sphere", (0.5 + 0.1 * (i % 3), 0.5, 0.5), (x + math.cos(a) * 4.6, y + math.sin(a) * 3.4, 0.15),
                 (0.5 + 0.15 * (i % 2), 0.45, 0.35))
        for k in range(5):  # lily pads and reeds
            lx, ly = x + random.uniform(-2.5, 2.5), y + random.uniform(-1.6, 1.6)
            prim(r, "cyl", (0.2, 0.55, 0.25), (lx, ly, 0.08), (0.3, 0.3, 0.015))
            if k % 2 == 0:
                prim(r, "sphere", (0.98, 0.7, 0.8), (lx, ly, 0.14), (0.08, 0.08, 0.08))
        for k in range(8):
            a = random.uniform(0, 6.28)
            rx, ry = x + math.cos(a) * 3.9, y + math.sin(a) * 2.8
            prim(r, "cone", (0.35, 0.5, 0.2), (rx, ry, 0), (0.06, 0.06, 1.2))
            prim(r, "cyl", (0.4, 0.25, 0.12), (rx, ry, 1.1), (0.04, 0.04, 0.25))
        # little wooden jetty
        for i in range(5):
            prim(r, "box", (0.5, 0.36, 0.2), (x + 4.2 + i * 0.5 - 1.5, y, 0.2), (0.45, 1.2, 0.07))
        self.solid((x, y, 0.5), (3.5, 2.5, 0.5), WALL)  # keep out of the water
        self.rects.append((x - 6, x + 6, y - 5, y + 5))

    def car(self, x, y, col):
        """Build a small parked car with body, cabin, window band, wheels and lights.

        Args:
            x, y: centre; the car is aligned along the X axis.
            col: body colour (the cabin is a darker shade).  It is solid and can be jumped on.
        """
        r = self.world
        dark = mix(col, (0, 0, 0), 0.35)
        prim(r, "box", col, (x, y, 0.55), (3.6, 1.6, 0.6))
        prim(r, "box", dark, (x - 0.2, y, 1.05), (1.9, 1.4, 0.55))
        prim(r, "box", (0.7, 0.85, 0.95), (x - 0.2, y, 1.08), (1.96, 1.44, 0.3))
        for sx in (-1.2, 1.2):
            for sy in (-0.8, 0.8):
                wy = y + (0.93 if sy > 0 else -0.68)
                prim(r, "cyl", (0.08, 0.08, 0.08), (x + sx, wy, 0.3), (0.3, 0.3, 0.25), (0, 90, 0))
        for s in (-1, 1):
            prim(r, "sphere", (1.0, 0.95, 0.6), (x + 1.8, y + s * 0.5, 0.65), (0.1, 0.12, 0.1)).setLightOff()
            prim(r, "sphere", (0.9, 0.1, 0.1), (x - 1.8, y + s * 0.5, 0.65), (0.08, 0.12, 0.08))
        self.solid((x, y, 0.7), (1.85, 0.85, 0.7), WALL | FLOOR)

    def parked_cars(self):
        """Park three differently coloured cars along the main street.
        """
        self.car(-30, -2.6, (0.85, 0.2, 0.2))
        self.car(26, 2.6, (0.2, 0.55, 0.65))
        self.car(-44, 2.6, (0.95, 0.8, 0.2))

    def bus_stop(self, x, y):
        """Build a bus stop shelter with glass back, roof, bench and a "BUS" sign post.

        Args:
            x, y: centre of the shelter.
        """
        r = self.world
        for px in (-1.5, 1.5):
            prim(r, "cyl", (0.25, 0.25, 0.3), (x + px, y - 0.7, 0), (0.05, 0.05, 2.4))
            self.solid((x + px, y - 0.7, 1.2), (0.06, 0.06, 1.2), WALL)
        prim(r, "box", (0.25, 0.4, 0.6), (x, y - 0.1, 2.45), (3.6, 1.9, 0.1), (0, -6, 0))
        glassify(prim(r, "box", (0.65, 0.85, 0.98), (x, y - 0.7, 1.3), (3.0, 0.04, 1.8)), 0.3)
        prim(r, "box", (0.5, 0.33, 0.18), (x, y - 0.35, 0.45), (2.2, 0.45, 0.06))
        for s in (-0.9, 0.9):
            prim(r, "box", (0.2, 0.2, 0.2), (x + s, y - 0.35, 0.22), (0.06, 0.4, 0.44))
        self.solid((x, y - 0.35, 0.23), (1.1, 0.25, 0.23), FLOOR)
        prim(r, "cyl", (0.3, 0.3, 0.3), (x + 2.2, y + 0.6, 0), (0.04, 0.04, 2.6))
        prim(r, "box", (0.15, 0.4, 0.85), (x + 2.2, y + 0.6, 2.6), (0.6, 0.05, 0.6))
        self.label("BUS", (x + 2.2, y + 0.56, 2.52), 0.3, 0)
        self.rects.append((x - 3, x + 3.5, y - 2, y + 2))

    def trees(self):
        """Plant up to 30 randomly placed trees (oak, pine, apple) away from roads and
        buildings, each with a solid trunk collider.
        """
        r = self.world
        self.tree_pos = []
        n = tries = 0
        while n < 30 and tries < 900:
            tries += 1
            x, y = random.uniform(-43, 43), random.uniform(-43, 43)
            if abs(x) < 9.5 or abs(y) < 9.5 or self.inside_rect(x, y):
                continue
            n += 1
            s = random.uniform(0.85, 1.25)
            kind = random.choice(("oak", "oak", "pine", "apple"))
            prim(r, "cyl", (0.42, 0.28, 0.16), (x, y, 0), (0.28 * s, 0.28 * s, 2.0 * s))
            if kind == "pine":
                for z, rad, hh in ((1.0, 1.6, 2.2), (2.2, 1.25, 1.9), (3.3, 0.85, 1.6)):
                    prim(r, "cone", (0.12, 0.4, 0.2), (x, y, z * s), (rad * s, rad * s, hh * s))
            else:
                g = random.choice([(0.2, 0.55, 0.25), (0.25, 0.6, 0.3), (0.3, 0.5, 0.2)])
                prim(r, "sphere", g, (x, y, 2.7 * s), (1.5 * s, 1.5 * s, 1.3 * s))
                prim(r, "sphere", g, (x, y, 3.6 * s), (1.0 * s, 1.0 * s, 0.9 * s))
                if kind == "apple":
                    for _ in range(9):
                        a, e = random.uniform(0, 6.28), random.uniform(-0.3, 0.8)
                        prim(r, "sphere", (0.85, 0.12, 0.12),
                             (x + math.cos(a) * 1.4 * s, y + math.sin(a) * 1.4 * s, (2.7 + e) * s), (0.12, 0.12, 0.12))
            self.solid((x, y, 2), (0.3 * s, 0.3 * s, 2), WALL)
            self.tree_pos.append((x, y, s))
            self.rects.append((x - 1.5, x + 1.5, y - 1.5, y + 1.5))

    def flowers_and_bushes(self):
        """Scatter wild flower clusters and round bushes over the grass, avoiding
        roads, buildings and other scenery.
        """
        r = self.world
        for _ in range(20):  # wild flower clusters
            cx, cy = random.uniform(-44, 44), random.uniform(-44, 44)
            if abs(cx) < 9 or abs(cy) < 9 or self.inside_rect(cx, cy):
                continue
            col = random.choice(FLOWERS)
            for _k in range(9):
                fx, fy = cx + random.gauss(0, 0.5), cy + random.gauss(0, 0.5)
                prim(r, "cyl", (0.2, 0.55, 0.25), (fx, fy, 0), (0.012, 0.012, 0.3))
                prim(r, "sphere", col if random.random() < 0.7 else random.choice(FLOWERS),
                     (fx, fy, 0.32), (0.07, 0.07, 0.07))
        n = tries = 0
        while n < 16 and tries < 300:
            tries += 1
            x, y = random.uniform(-44, 44), random.uniform(-44, 44)
            if abs(x) < 9.5 or abs(y) < 9.5 or self.inside_rect(x, y):
                continue
            n += 1
            s = random.uniform(0.6, 0.95)
            prim(r, "sphere", (0.18, 0.48, 0.22), (x, y, 0.4 * s), (0.8 * s, 0.8 * s, 0.6 * s))
            prim(r, "sphere", (0.25, 0.58, 0.28), (x + 0.3 * s, y + 0.1, 0.55 * s), (0.5 * s, 0.5 * s, 0.4 * s))
            self.solid((x, y, 0.4), (0.5 * s, 0.5 * s, 0.4), WALL)

    # ---- extra detail: tarmac, grass, shadows, sky --------------------------
    def street_details(self):
        """Add all the small details that make the roads and pavements look used and real.

        Tarmac: speckled aggregate, repair patches in two shades, hairline cracks,
        solid white lane-edge lines, stop lines, storm drains with grates,
        manhole covers with a pattern, and shallow puddles with a glint.
        Kerbs and pavements: raised stone kerbs along both roads, paving-slab
        joints on every pavement, and a patterned circle in the Town Hall plaza.
        Everything is flat and static, so it is merged into the world mesh.
        """
        r = self.world
        white = (0.93, 0.93, 0.88)
        # --- tarmac speckle (small lighter / darker stones in the asphalt) ---
        for _ in range(650):
            if random.random() < 0.7:
                x, y = random.uniform(-48, 48), random.uniform(-3.9, 3.9)
            else:
                x, y = random.uniform(-3.9, 3.9), random.uniform(-48, 19)
            if abs(x) < 2.7 and abs(y) < 2.7:
                continue
            g = random.uniform(0.12, 0.34)
            prim(r, "box", (g, g, g + 0.01), (x, y, 0.021),
                 (random.uniform(0.03, 0.12), random.uniform(0.03, 0.12), 0.004))
        # --- repair patches (slightly lighter / darker rectangles) ---
        for k in range(10):
            if k % 2 == 0:
                px, py = random.uniform(-45, 45), random.uniform(-3.2, 3.2)
            else:
                px, py = random.uniform(-3.2, 3.2), random.uniform(-45, 17)
            if abs(px) < 3.5 and abs(py) < 3.5:
                continue
            g = random.choice((0.17, 0.29))
            prim(r, "box", (g, g, g + 0.015), (px, py, 0.0215), (random.uniform(1.0, 2.6), random.uniform(0.8, 1.6), 0.003),
                 (random.uniform(-5, 5), 0, 0))
        # --- hairline cracks: short zig-zag chains of dark thin boxes ---
        for _ in range(14):
            if random.random() < 0.6:
                x, y = random.uniform(-45, 45), random.uniform(-3.5, 3.5)
            else:
                x, y = random.uniform(-3.5, 3.5), random.uniform(-45, 17)
            if abs(x) < 3 and abs(y) < 3:
                continue
            ang = random.uniform(0, 360)
            for _s in range(5):
                ln = random.uniform(0.3, 0.6)
                rad = math.radians(ang)
                mx, my = x - math.sin(rad) * ln / 2, y + math.cos(rad) * ln / 2
                prim(r, "box", (0.05, 0.05, 0.06), (x + (mx - x) , y + (my - y), 0.0218), (0.012, ln, 0.003), (ang, 0, 0))
                x, y = x - math.sin(rad) * ln, y + math.cos(rad) * ln
                ang += random.uniform(-35, 35)
        # --- lane edge lines (broken where the side street joins) ---
        for sy in (-1, 1):
            for a0, a1 in ((-49, -4.8), (4.8, 49)):
                prim(r, "box", white, ((a0 + a1) / 2, sy * 3.65, 0.022), (a1 - a0, 0.12, 0.004))
        for sx in (-1, 1):
            for a0, a1 in ((-49, -4.8), (4.8, 19)):
                prim(r, "box", white, (sx * 3.65, (a0 + a1) / 2, 0.022), (0.12, a1 - a0, 0.004))
        # --- stop lines before the junction ---
        for sx in (-1, 1):
            prim(r, "box", white, (sx * 8.5, -sx * 1.95, 0.022), (0.35, 3.5, 0.004))
        prim(r, "box", white, (1.95, 8.5, 0.022), (3.5, 0.35, 0.004))
        prim(r, "box", white, (-1.95, -8.5, 0.022), (3.5, 0.35, 0.004))
        # --- kerbs: stone strips between road and pavement ---
        kerb = (0.64, 0.63, 0.6)
        for sy in (-1, 1):
            for a0, a1 in ((-50, -4.2), (4.2, 50)):
                prim(r, "box", kerb, ((a0 + a1) / 2, sy * 4.075, 0.03), (a1 - a0, 0.15, 0.06))
        for sx in (-1, 1):
            for a0, a1 in ((4.2, 20), (-50, -4.2)):
                prim(r, "box", kerb, (sx * 4.075, (a0 + a1) / 2, 0.03), (0.15, a1 - a0, 0.06))
        # --- storm drains with slotted grates ---
        for x, sy in ((-24, -1), (12, 1), (30, -1), (-40, 1), (22, 1)):
            prim(r, "box", (0.06, 0.06, 0.07), (x, sy * 3.85, 0.0215), (0.8, 0.3, 0.006))
            for k in range(6):
                prim(r, "box", (0.35, 0.35, 0.37), (x - 0.325 + k * 0.13, sy * 3.85, 0.0255), (0.03, 0.27, 0.004))
        # --- manhole covers: rim, disc and a cross-hatch pattern ---
        for x, y in ((-20, -1.7), (15, 1.7), (0.5, -25), (-1.6, 10), (36, 0.9), (-36, -1.0)):
            prim(r, "cyl", (0.1, 0.1, 0.11), (x, y, 0.0205), (0.43, 0.43, 0.005))
            prim(r, "cyl", (0.3, 0.3, 0.32), (x, y, 0.0225), (0.38, 0.38, 0.004))
            for ang in (0, 60, 120):
                prim(r, "box", (0.2, 0.2, 0.22), (x, y, 0.0275), (0.62, 0.03, 0.003), (ang, 0, 0))
        # --- puddles: flat translucent blue-grey ellipses with a bright glint ---
        for x, y in ((-14, -3.3), (21, 3.2), (0.6, -14.5), (-33, 2.8)):
            rx, ry = random.uniform(0.5, 0.9), random.uniform(0.35, 0.6)
            glassify(prim(r, "cyl", (0.4, 0.5, 0.6), (x, y, 0.0225), (rx, ry, 0.002)), 0.55)
            prim(r, "box", (1, 1, 1), (x - rx * 0.3, y + ry * 0.2, 0.0255), (rx * 0.5, 0.03, 0.002), (20, 0, 0)).setLightOff()
        # --- paving-slab joints on every pavement ---
        joint = (0.6, 0.59, 0.55)
        for sx in (-1, 1):
            for sy in (-1, 1):
                x_lo, x_hi = (4.2, 49) if sx > 0 else (-49, -4.2)
                prim(r, "box", joint, ((x_lo + x_hi) / 2, sy * 6, 0.0415), (x_hi - x_lo, 0.02, 0.003))
                for k in range(int(x_hi - x_lo)):
                    prim(r, "box", joint, (x_lo + k + 0.5, sy * 6, 0.0415), (0.02, 3.9, 0.003))
        for sx in (-1, 1):
            for y_lo, y_hi in ((8.2, 19.5), (-49, -8.2)):
                prim(r, "box", joint, (sx * 6, (y_lo + y_hi) / 2, 0.0415), (0.02, y_hi - y_lo, 0.003))
                for k in range(int(y_hi - y_lo)):
                    prim(r, "box", joint, (sx * 6, y_lo + k + 0.5, 0.0415), (3.9, 0.02, 0.003))
        # --- plaza medallion in front of the Town Hall ---
        for rad, z, col in ((2.5, 0.041, (0.82, 0.72, 0.55)), (2.1, 0.0445, (0.62, 0.5, 0.36)),
                            (1.75, 0.048, (0.82, 0.72, 0.55))):
            prim(r, "cyl", col, (0, 22, z), (rad, rad, 0.003))
        for k in range(8):                                   # compass star
            prim(r, "box", (0.45, 0.33, 0.2), (0, 22, 0.0515), (0.1, 3.3, 0.003), (k * 22.5, 0, 0))

    def grass_and_pebbles(self):
        """Cover the lawns with grass clumps and scatter pebbles beside the roads.

        About 170 clumps of four slim blades (the "tuft" shape pointing up, with
        random lean and green shade) are planted wherever the ground is neither road,
        pavement, plaza nor occupied by a building.  About 90 tiny grey pebbles lie
        along the kerbs.
        """
        r = self.world
        n = tries = 0
        while n < 170 and tries < 3000:
            tries += 1
            x, y = random.uniform(-45, 45), random.uniform(-45, 45)
            if abs(y) < 8.6 or (abs(x) < 8.6 and y < 26.5) or self.inside_rect(x, y):
                continue
            n += 1
            shade = random.uniform(0.85, 1.15)
            for _ in range(4):
                prim(r, "tuft", (0.25 * shade, 0.58 * shade, 0.2 * shade),
                     (x + random.uniform(-0.08, 0.08), y + random.uniform(-0.08, 0.08), 0),
                     (0.012, random.uniform(0.12, 0.26), 0.012), (random.uniform(0, 360), random.uniform(68, 90), 0))
        for _ in range(90):
            x = random.uniform(-48, 48)
            y = random.choice((-1, 1)) * random.uniform(8.3, 9.0)
            g = random.uniform(0.4, 0.62)
            prim(r, "sphere_lo", (g, g, g * 0.95), (x, y, 0.01), (random.uniform(0.02, 0.06), random.uniform(0.02, 0.05), 0.02))

    def flat_poly(self, pts, z, alpha):
        """Draw a flat, dark, translucent polygon on the ground (used for cast shadows).

        Args:
            pts: convex polygon as a list of (x, y) points in order around the outline.
            z: height of the polygon above the ground.
            alpha: opacity (0..1) of the black shadow.
        """
        m = Mesh((0, 0, 0))
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        c = m.v((cx, cy, z), (0, 0, 1))
        ring = [m.v((x, y, z), (0, 0, 1)) for x, y in pts]
        for i in range(len(ring)):
            m.tri(c, ring[i], ring[(i + 1) % len(ring)])
        gn = GeomNode("shadow")
        gn.addGeom(m.geom())
        np = self.world.attachNewNode(gn)
        glassify(np, alpha)
        np.setLightOff()
        np.setDepthWrite(False)

    def add_shadows(self):
        """Paint soft cast shadows on the ground so buildings and trees feel solid.

        The sun shines along heading -35 degrees and is 50 degrees above the horizon,
        so shadows are thrown towards +X/+Y by height * 0.84 metres.  Each building
        gets the convex hull of its footprint and the footprint shifted by that
        offset; each tree gets an ellipse offset the same way.
        """
        sun, k = (0.574, 0.819), 0.839

        def hull(points):
            """Convex hull of 2D points (Andrew's monotone chain), counter-clockwise."""
            pts_ = sorted(set(points))

            def cross(o, a, b):
                """Z component of the cross product (a - o) x (b - o)."""
                return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

            lower, upper = [], []
            for p in pts_:
                while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
                    lower.pop()
                lower.append(p)
            for p in reversed(pts_):
                while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
                    upper.pop()
                upper.append(p)
            return lower[:-1] + upper[:-1]

        for _name, cx, cy, w, d, h in self.buildings:
            ox, oy = sun[0] * h * k, sun[1] * h * k
            fp = [(cx - w / 2, cy - d / 2), (cx + w / 2, cy - d / 2), (cx + w / 2, cy + d / 2), (cx - w / 2, cy + d / 2)]
            self.flat_poly(hull(fp + [(x + ox, y + oy) for x, y in fp]), 0.058, 0.22)
        for x, y, s in self.tree_pos:
            sh = glassify(prim(self.world, "cyl", (0, 0, 0), (x + sun[0] * 2.6 * s, y + sun[1] * 2.6 * s, 0.058),
                               (1.9 * s, 1.5 * s, 0.002), (math.degrees(math.atan2(-sun[0], sun[1])), 0, 0)), 0.2)
            sh.setLightOff()
            sh.setDepthWrite(False)

    def sun_and_clouds(self):
        """Add a glowing sun disc with halos and a set of drifting clouds.

        The sun sits opposite the light direction.  Clouds live under their own
        (non-flattened) node so `fx_task` can slide them across the sky slowly.
        """
        pos = (-146, -211, 306)
        prim(self.world, "sphere", (1.0, 0.97, 0.8), pos, (22, 22, 22)).setLightOff()
        for rad, a in ((34, 0.16), (52, 0.09), (80, 0.05)):
            halo = glassify(prim(self.world, "sphere", (1.0, 0.95, 0.7), pos, (rad, rad, rad)), a)
            halo.setLightOff()
            halo.setDepthWrite(False)
        self.cloud_root = self.render.attachNewNode("clouds")
        for _ in range(11):
            c = self.cloud_root.attachNewNode("cloud")
            for j in range(4):
                prim(c, "sphere", (1, 1, 1), (j * 5.5 - 8, random.uniform(-2, 2), random.uniform(-0.6, 0.6)),
                     (random.uniform(5.5, 8), random.uniform(4, 5.5), random.uniform(2, 2.8))).setLightOff()
            c.setPos(random.uniform(-100, 100), random.uniform(-100, 100), random.uniform(55, 82))
            c.flattenStrong()

    # ---- extra detail: building exteriors and interiors ---------------------
    def wall_texture(self, axis, fixed, a, b, za, zb, t, color, isign, style):
        """Add brick courses / clapboard lines and a stone plinth to one exterior wall piece.

        Thin darker lines every 28 cm (brick) or 20 cm (siding) are laid just
        proud of the outer face, giving the wall visible mortar courses or
        overlapping boards.  The lowest 45 cm of every piece gets a grey stone
        plinth that sticks out slightly.

        Args:
            axis, fixed: wall orientation ("x" or "y") and the constant coordinate of its centre line.
            a, b: start and end along the wall; za, zb: bottom and top of this piece.
            t: wall thickness; color: wall colour; isign: direction towards the interior.
            style: "brick", "siding" or None.
        """
        r = self.world
        out = -isign * (t / 2 + 0.004)
        L, m = b - a, (a + b) / 2

        def ctr(z, o):
            """World position of a point at height z and offset o from the wall centre line."""
            return (m, fixed + o, z) if axis == "x" else (fixed + o, m, z)

        def size(th, zh):
            """Size of a strip as long as this piece, `th` thick and `zh` tall."""
            return (L, th, zh) if axis == "x" else (th, L, zh)

        if L < 0.15 or style is None:
            return
        step = 0.28 if style == "brick" else 0.2
        line = mix(color, (0.15, 0.1, 0.08), 0.32 if style == "brick" else 0.22)
        z = max(za, 0.45) + 0.14
        while z < zb - 0.05:
            prim(r, "box", line, ctr(z, out), size(0.008, 0.012 if style == "brick" else 0.018))
            z += step
        if za < 0.45:
            top = min(zb, 0.45)
            prim(r, "box", (0.55, 0.54, 0.52), ctr((za + top) / 2, -isign * (t / 2 + 0.025)), size(0.05, top - za))

    def blade_sign(self, icon, x, fy, f, z):
        """Hang a double-sided shop sign on a bracket sticking out from the wall.

        The board is perpendicular to the facade so it can be read while walking
        along the street.  Each face carries a simple emblem for the shop:
        an open book (library), an apple (store), a coffee cup (cafe) or an
        envelope (post office).

        Args:
            icon: "book", "apple", "cup" or "letter".
            x: world X of the bracket; fy: world Y of the front wall.
            f: +1/-1, direction the facade faces; z: height of the board centre.
        """
        r = self.world
        metal = (0.2, 0.2, 0.22)
        py = fy + f * 0.62
        prim(r, "box", metal, (x, fy + f * 0.35, z + 0.45), (0.05, 0.7, 0.05))
        for dy in (-0.25, 0.25):
            prim(r, "box", metal, (x, py + dy, z + 0.36), (0.012, 0.012, 0.14))
        prim(r, "box", (0.3, 0.2, 0.12), (x, py, z), (0.06, 0.7, 0.55))
        for sx in (-1, 1):
            xo = x + sx * 0.037
            if icon == "book":
                for dy in (-0.1, 0.1):
                    prim(r, "box", (0.95, 0.93, 0.85), (xo, py + dy, z), (0.012, 0.17, 0.3))
                prim(r, "box", (0.5, 0.1, 0.1), (xo, py, z), (0.014, 0.03, 0.32))
            elif icon == "apple":
                prim(r, "sphere", (0.8, 0.15, 0.15), (xo, py, z - 0.03), (0.012, 0.14, 0.14))
                prim(r, "sphere", (0.25, 0.6, 0.25), (xo, py + 0.05, z + 0.14), (0.012, 0.06, 0.03))
            elif icon == "cup":
                prim(r, "box", (0.97, 0.97, 0.95), (xo, py, z - 0.02), (0.012, 0.16, 0.14))
                prim(r, "box", (0.97, 0.97, 0.95), (xo, py + 0.12, z - 0.02), (0.012, 0.05, 0.08))
                prim(r, "box", (0.97, 0.97, 0.95), (xo, py, z - 0.1), (0.012, 0.22, 0.02))
                for dy in (-0.04, 0.04):
                    prim(r, "box", (0.75, 0.75, 0.78), (xo, py + dy, z + 0.12), (0.012, 0.015, 0.1))
            elif icon == "letter":
                prim(r, "box", (0.96, 0.92, 0.8), (xo, py, z), (0.012, 0.34, 0.22))
                for sgn in (-1, 1):
                    prim(r, "box", (0.5, 0.4, 0.3), (xo, py, z + 0.03), (0.014, 0.2, 0.012), (0, sgn * 35, 0))

    def building_details(self, name, cx, cy, w, d, h, f, fy, x0, x1, wall, dw, dh, fronts, win_hw, z0w, z1w, gable, cfg):
        """Add the exterior details of one building.

        Door surround (jambs and lintel), two glowing wall lanterns with soft halos,
        a drainpipe, window shutters with louvre slats, a hanging blade sign, and
        either (for flat-roofed stone/brick buildings) alternating corner quoins and
        a row of dentils under the cornice, or (for gabled houses) white corner
        boards, individual roof shingle rows, gutters and a ridge cap.  Chimney or
        roof-vent smoke is also started here.

        Args:
            name: sign text ("" for houses); cx, cy, w, d, h: centre, size, height.
            f: +1/-1 facing of the street side; fy: Y of the front wall; x0, x1: left/right wall X.
            wall: wall colour; dw, dh: door width and height.
            fronts: world X of the front windows; win_hw, z0w, z1w: window half width, bottom, top.
            gable: roof colour for pitched roofs or None; cfg: entry of BUILDING_DETAILS.
        """
        r = self.world
        cream, stone = (0.93, 0.9, 0.8), (0.9, 0.87, 0.78)
        for s in (-1, 1):                                           # door surround
            prim(r, "box", cream, (cx + s * (dw / 2 + 0.07), fy + f * 0.05, (dh + 0.1) / 2), (0.14, 0.16, dh + 0.1))
        prim(r, "box", cream, (cx, fy + f * 0.05, dh + 0.07), (dw + 0.42, 0.16, 0.14))
        for s in (-1, 1):                                           # wall lanterns with halos
            lx = cx + s * (dw / 2 + 0.45)
            prim(r, "box", (0.15, 0.15, 0.17), (lx, fy + f * 0.09, 2.1), (0.05, 0.14, 0.05))
            prim(r, "sphere", (1.0, 0.85, 0.5), (lx, fy + f * 0.18, 2.0), (0.09, 0.09, 0.12)).setLightOff()
            halo = glassify(prim(r, "sphere", (1.0, 0.85, 0.5), (lx, fy + f * 0.18, 2.0), (0.4, 0.4, 0.4)), 0.16)
            halo.setLightOff()
            halo.setDepthWrite(False)
        prim(r, "cyl", (0.5, 0.52, 0.56), (x0 + 0.2, fy + f * 0.07, 0.1), (0.045, 0.045, h - 0.35))    # drainpipe
        for z in (0.6, h * 0.5, h - 0.6):
            prim(r, "box", (0.3, 0.3, 0.33), (x0 + 0.2, fy + f * 0.07, z), (0.1, 0.1, 0.04))
        if cfg.get("shutters"):                                     # louvred shutters beside each front window
            col = mix(wall, (0.1, 0.3, 0.22), 0.75)
            for c in fronts:
                for s in (-1, 1):
                    sx = c + s * (win_hw + 0.28)
                    prim(r, "box", col, (sx, fy + f * 0.05, (z0w + z1w) / 2), (0.5, 0.06, z1w - z0w))
                    for k in range(5):
                        prim(r, "box", mix(col, (1, 1, 1), 0.25), (sx, fy + f * 0.085, z0w + 0.18 + k * (z1w - z0w - 0.3) / 4),
                             (0.4, 0.02, 0.04))
        corners = [(x0, cy - d / 2, -1, -1), (x0, cy + d / 2, -1, 1), (x1, cy - d / 2, 1, -1), (x1, cy + d / 2, 1, 1)]
        if gable:
            for xc, yc, sx, sy in corners:                          # white corner boards
                prim(r, "box", cream, (xc - sx * 0.04, yc - sy * 0.04, h / 2), (0.14, 0.14, h))
            ang = math.atan2(1.8, d / 2 + 0.4)
            strip = (d / 2 + 0.4) / math.cos(ang) / 9
            for sg in (-1, 1):                                      # shingle rows, gutter
                for k in range(9):
                    u = (k + 0.5) / 9
                    y = cy + sg * (d / 2 + 0.4) * (1 - u) + sg * math.sin(ang) * 0.025
                    z = h + 1.8 * u + math.cos(ang) * 0.025
                    prim(r, "box", mix(gable, (0, 0, 0), 0.18 if k % 2 else 0.0), (cx, y, z),
                         (w + 0.86, strip * 0.95, 0.03), (0, -sg * math.degrees(ang), 0))
                prim(r, "box", (0.5, 0.52, 0.56), (cx, cy + sg * (d / 2 + 0.43), h - 0.02), (w + 0.82, 0.07, 0.07))
            prim(r, "box", mix(gable, (0, 0, 0), 0.35), (cx, cy, h + 1.82), (w + 0.9, 0.12, 0.08))
        else:
            for xc, yc, sx, sy in corners:                          # alternating corner quoins
                for k in range(int((h - 0.9) / 0.42)):
                    lx_, ly_ = (0.42, 0.3) if k % 2 == 0 else (0.3, 0.42)
                    prim(r, "box", stone, (xc - sx * (lx_ / 2 - 0.012), yc - sy * (ly_ / 2 - 0.012), 0.75 + 0.42 * k),
                         (lx_, ly_, 0.2))
            nx = int((w - 0.4) / 0.32)                              # dentils under the cornice
            for i in range(nx + 1):
                x = x0 + 0.2 + i * (w - 0.4) / nx
                for yface, dirn in ((fy, f), (cy - f * d / 2, -f)):
                    prim(r, "box", cream, (x, yface + dirn * 0.07, h - 0.27), (0.13, 0.12, 0.1))
            ny = int((d - 0.4) / 0.32)
            for i in range(ny + 1):
                y = cy - d / 2 + 0.2 + i * (d - 0.4) / ny
                for xface, dirn in ((x0, -1), (x1, 1)):
                    prim(r, "box", cream, (xface + dirn * 0.07, y, h - 0.27), (0.12, 0.13, 0.1))
        if cfg.get("icon"):
            self.blade_sign(cfg["icon"], x1 - 0.6, fy, f, h - 1.2)
        smoke = cfg.get("smoke")
        if smoke == "chimney":
            self.smokes.append(Smoke(self.render, (cx + 1.8, cy - f * 0.5, h + 2.65)))
        elif smoke == "vent":
            self.smokes.append(Smoke(self.render, (cx + w / 2 - 1.5, cy - f * (d / 2 - 1.4), h + 1.3),
                                     drift=(0.3, 0.1), rise=2.0, size=0.09, rate=0.3, tint=(0.95, 0.95, 0.97)))

    def interior_details(self, ins, name, cx, cy, w, d, h, f, t, y_front, y_back, dw, fronts, win_hw, z0w, z1w, c1, c2, cfg):
        """Add the finishing touches inside one building.

        Skirting boards and crown moulding around every wall, plank-by-plank wooden
        floor boards (for wood floors), ceiling beams, painted wainscot panelling with a
        top rail (cafe, post office, town hall), and curtains with rods at the front windows.

        Args:
            ins: the interior node receiving the visuals; name/cx/cy/w/d/h: building data.
            f, t: facing and wall thickness; y_front, y_back: Y of the front and back wall centre lines.
            dw: door width; fronts, win_hw, z0w, z1w: front window data.
            c1, c2: floor colours (c2 None = wooden floor); cfg: entry of BUILDING_DETAILS.
        """
        x0, x1 = cx - w / 2, cx + w / 2
        iw, idp = w - 2 * t, d - 2 * t
        ceil = h - 0.3
        wood_dark, cream = (0.32, 0.21, 0.14), (0.93, 0.9, 0.82)

        def trim(axis, fixed, a0, a1, isign, z, hh, th, col):
            """Place a strip along the inner face of a wall (skirting, moulding, panelling)."""
            if a1 - a0 < 0.05:
                return
            m, L = (a0 + a1) / 2, a1 - a0
            off = isign * (t / 2 + 0.04 + th / 2)
            ctr = (m, fixed + off, z) if axis == "x" else (fixed + off, m, z)
            size = (L, th, hh) if axis == "x" else (th, L, hh)
            prim(ins, "box", col, ctr, size)

        s0, s1 = cy - d / 2 + t, cy + d / 2 - t
        runs = [("x", y_front, x0 + t, x1 - t, -f), ("x", y_back, x0 + t, x1 - t, f),
                ("y", x0 + t / 2, s0, s1, 1), ("y", x1 - t / 2, s0, s1, -1)]
        for axis, fixed, a0, a1, isign in runs:
            if axis == "x" and fixed == y_front:                  # skirting stops at the doorway
                trim(axis, fixed, a0, cx - dw / 2, isign, 0.11, 0.12, 0.04, wood_dark)
                trim(axis, fixed, cx + dw / 2, a1, isign, 0.11, 0.12, 0.04, wood_dark)
            else:
                trim(axis, fixed, a0, a1, isign, 0.11, 0.12, 0.04, wood_dark)
            trim(axis, fixed, a0, a1, isign, ceil - 0.05, 0.1, 0.05, cream)            # crown moulding
            if cfg.get("wainscot") and not (axis == "x" and fixed == y_front):
                trim(axis, fixed, a0, a1, isign, 0.45, 0.8, 0.05, cfg["wainscot"])        # panelling
                trim(axis, fixed, a0, a1, isign, 0.87, 0.05, 0.07, mix(cfg["wainscot"], (1, 1, 1), 0.35))  # top rail
        if c2 is None:                                            # wooden floor boards
            n = int(iw / 0.22)
            for i in range(n):
                col = mix(c1, (0.1, 0.06, 0.03) if random.random() < 0.5 else (1, 0.9, 0.7), random.uniform(0.03, 0.22))
                prim(ins, "box", col, (cx - iw / 2 + (i + 0.5) * iw / n, cy, 0.0515), (iw / n - 0.012, idp - 0.02, 0.003))
        if cfg.get("beams"):                                      # exposed ceiling beams
            nb = max(1, int(idp / 2.3))
            for k in range(1, nb + 1):
                prim(ins, "box", wood_dark, (cx, cy - idp / 2 + k * idp / (nb + 1), ceil - 0.07), (iw, 0.2, 0.14))
        zm = (z0w + z1w) / 2
        for i, c in enumerate(fronts):                            # curtains and rods
            col = CURTAINS[(i + int(abs(cx))) % len(CURTAINS)]
            yc = y_front + (-f) * (t / 2 + 0.1)
            prim(ins, "box", (0.7, 0.55, 0.2), (c, yc, z1w + 0.2), (2 * win_hw + 0.5, 0.03, 0.03))
            for s in (-1, 1):
                px = c + s * (win_hw - 0.02)
                for k in range(3):
                    prim(ins, "box", mix(col, (1, 1, 1), 0.12 * k), (px + s * (k - 1) * 0.09, yc + (-f) * (k % 2) * 0.025, zm + 0.1),
                         (0.1, 0.04, z1w - z0w + 0.45))
    # ---- animated effects: water, wildlife, smoke, clouds --------------------
    def setup_water_effects(self):
        """Create the animated water: fountain jets, ripples, sparkles, koi and ducks.

        Fountain: eight arcing jets (six droplets each) and a top fountain (six
        streams of five droplets) made of small translucent spheres that follow
        parabolas, plus four expanding ripple rings on the basin surface.
        Pond: three random ripple rings, 26 glittering sparkles, three koi that
        swim in ellipses with wagging tails and two ducks that paddle around.
        All parts live under `render` (not the flattened world) because they move;
        `update_water` animates them every frame.
        """
        self.drops, self.rings, self.sparkles, self.fish, self.ducks = [], [], [], [], []
        for j in range(8):
            for k in range(6):
                self._drop("jet", j * math.pi / 4 + 0.2, k / 6.0)
        for j in range(6):
            for k in range(5):
                self._drop("top", j * math.pi / 3, k / 5.0)
        for i in range(4):
            n = glassify(prim(self.render, "torus", (1, 1, 1), (0, 0, 0.735), (1, 1, 0.03)), 0.3)
            n.setDepthWrite(False)
            self.rings.append(("fountain", n, i / 4.0, None))
        px, py = self.pond_pos
        for i in range(3):
            n = glassify(prim(self.render, "torus", (1, 1, 1), (px, py, 0.088), (0.5, 0.4, 0.012)), 0.3)
            n.setDepthWrite(False)
            self.rings.append(("pond", n, i / 3.0, [px, py, -1]))
        for _ in range(16):                                         # fountain sparkles
            self._sparkle((random.uniform(-1.7, 1.7), random.uniform(-1.7, 1.7), 0.75))
        for _ in range(26):                                         # pond sparkles
            a, rr = random.uniform(0, 6.28), math.sqrt(random.random())
            self._sparkle((px + math.cos(a) * 3.9 * rr, py + math.sin(a) * 2.7 * rr, 0.092))
        for i in range(3):                                          # koi
            body = self.render.attachNewNode("koi")
            orange = random.choice(((0.95, 0.5, 0.18), (0.95, 0.95, 0.92), (0.9, 0.3, 0.1)))
            prim(body, "sphere", orange, (0, 0, 0), (0.075, 0.2, 0.05))
            prim(body, "sphere", (0.97, 0.95, 0.9) if orange[0] < 0.94 or orange[1] < 0.9 else (0.95, 0.5, 0.18),
                 (0, 0.03, 0.03), (0.05, 0.08, 0.03))
            for s in (-1, 1):
                prim(body, "sphere", (0.05, 0.05, 0.05), (s * 0.04, 0.17, 0.025), (0.012, 0.012, 0.012))
                prim(body, "sphere", orange, (s * 0.09, 0.05, -0.01), (0.05, 0.03, 0.008))
            tail = body.attachNewNode("tail")
            tail.setPos(0, -0.19, 0)
            prim(tail, "sphere", orange, (0, -0.09, 0), (0.05, 0.1, 0.012))
            self.fish.append((body, tail, random.uniform(0, 6.28), (random.uniform(1.8, 2.8), random.uniform(1.1, 1.8)),
                              random.choice((-1, 1)) * random.uniform(0.25, 0.45)))
        for i in range(2):                                          # ducks
            body = self.render.attachNewNode("duck")
            white = (0.97, 0.97, 0.95)
            prim(body, "sphere", white, (0, 0, 0), (0.15, 0.22, 0.11))
            prim(body, "sphere", white, (0, 0.2, 0.12), (0.065, 0.07, 0.07))
            prim(body, "sphere", white, (0, -0.2, 0.06), (0.07, 0.1, 0.06))
            prim(body, "tuft", (0.95, 0.6, 0.15), (0, 0.255, 0.115), (0.025, 0.07, 0.02))
            for s in (-1, 1):
                prim(body, "sphere", (0.8, 0.8, 0.78), (s * 0.12, -0.02, 0.04), (0.03, 0.14, 0.07))
                prim(body, "sphere", (0.05, 0.05, 0.05), (s * 0.03, 0.245, 0.14), (0.012, 0.012, 0.012))
            self.ducks.append((body, random.uniform(0, 6.28), (random.uniform(2.6, 3.4), random.uniform(1.8, 2.3)),
                               random.choice((-1, 1)) * random.uniform(0.12, 0.2)))

    def _drop(self, kind, ang, phase):
        """Create one fountain water droplet (translucent blue-white mini sphere) and register it."""
        n = glassify(prim(self.render, "sphere_lo", (0.8, 0.93, 1.0), (0, 0, -5), (0.035, 0.035, 0.05)), 0.8)
        n.setDepthWrite(False)
        self.drops.append((n, kind, ang, phase))

    def _sparkle(self, pos):
        """Create one light glint (tiny unlit white sphere) at `pos`, to twinkle on the water."""
        n = glassify(prim(self.render, "sphere_lo", (1, 1, 0.95), pos, (0.035, 0.035, 0.035)), 0.9)
        n.setLightOff()
        n.setDepthWrite(False)
        self.sparkles.append((n, random.uniform(0, 6.28)))

    def update_water(self, t):
        """Animate all water effects for time `t` (seconds).

        * droplets follow parabolas: jets arc from the nozzle ring to the basin,
          the top fountain falls from the finial; they fade in/out at the ends;
        * ripple rings expand and fade; pond rings re-appear at a new random place
          every cycle;
        * sparkles twinkle with a sharply peaked sine so they flash briefly;
        * koi swim ellipses (tail wagging), ducks paddle slower and bob.
        """
        for n, kind, ang, ph in self.drops:
            u = (t * 0.9 + ph) % 1.0
            if kind == "jet":
                rr, z = 0.9 + 1.1 * u, 1.0 + 2.9 * u * (1 - u) - 0.28 * u
            else:
                rr, z = 1.7 * u, 2.95 - 2.22 * u * u
            n.setPos(math.cos(ang) * rr, math.sin(ang) * rr, z)
            n.setColorScale(1, 1, 1, 0.8 if 0.03 < u < 0.97 else 0.0)
        px, py = self.pond_pos
        for kind, n, ph, st in self.rings:
            u = (t * 0.35 + ph) % 1.0
            if kind == "fountain":
                rr = 0.35 + 1.4 * u
                n.setScale(rr, rr, 0.03)
            else:
                cyc = int(t * 0.35 + ph)
                if st[2] != cyc:
                    st[2] = cyc
                    n.setPos(px + random.uniform(-2.2, 2.2), py + random.uniform(-1.4, 1.4), 0.088)
                rr = 0.1 + 0.7 * u
                n.setScale(rr, rr * 0.75, 0.012)
            n.setColorScale(1, 1, 1, 0.4 * (1 - u))
        for n, ph in self.sparkles:
            n.setColorScale(1, 1, 0.95, max(0.0, math.sin(t * 2.4 + ph * 9.0)) ** 8)
        for body, tail, ph, (rx, ry), sp in self.fish:
            a = ph + t * sp
            dx, dy = -rx * math.sin(a) * sp, ry * math.cos(a) * sp
            body.setPos(px + rx * math.cos(a), py + ry * math.sin(a), 0.092)
            body.setH(math.degrees(math.atan2(-dx, dy)))
            tail.setH(math.sin(t * 6 + ph) * 25)
        for body, ph, (rx, ry), sp in self.ducks:
            a = ph + t * sp
            dx, dy = -rx * math.sin(a) * sp, ry * math.cos(a) * sp
            body.setPos(px + rx * math.cos(a), py + ry * math.sin(a), 0.13 + 0.012 * math.sin(t * 2 + ph))
            body.setH(math.degrees(math.atan2(-dx, dy)))
            body.setR(math.sin(t * 1.5 + ph) * 3)

    def setup_life(self):
        """Create birds circling overhead and butterflies fluttering over the flower beds."""
        self.birds = [Bird(self.render, (random.uniform(-10, 10), random.uniform(-10, 10)), random.uniform(18, 38),
                           random.uniform(10, 22), random.choice((-1, 1)) * random.uniform(0.12, 0.25),
                           random.uniform(0, 6.28), random.choice(((0.95, 0.95, 0.97), (0.22, 0.22, 0.27))))
                      for _ in range(6)]
        homes = [(9.5, 23), (9.5, 19.5), (-9.5, 19.2), (-31, 20), (28, 30), (-28, -30), (33, -25), (-12, 36)]
        self.butterflies = [Butterfly(self.render, h, random.choice(((0.95, 0.6, 0.15), (0.3, 0.6, 0.95),
                                                                      (0.95, 0.85, 0.2), (0.85, 0.35, 0.7))))
                            for h in homes]

    def fx_task(self, task):
        """Per-frame task that animates all effects: smoke, birds, butterflies, water and clouds.

        Args:
            task: Panda3D task object (its `time` drives the animations).

        Returns:
            `task.cont` so it keeps running every frame.
        """
        t = task.time
        dt = min(ClockObject.getGlobalClock().getDt(), 0.05)
        for s in self.smokes:
            s.update(t)
        for b in self.birds:
            b.update(t)
        for b in self.butterflies:
            b.update(t)
        self.update_water(t)
        for c in self.cloud_root.getChildren():
            c.setX(c.getX() + 0.5 * dt)
            if c.getX() > 115:
                c.setX(-115)
        return task.cont

    # ---- player & physics ----------------------------------------------
    def setup_player(self):
        """Create the player bear and its collision physics.

        A body sphere (WALL mask) is moved out of walls by a `CollisionHandlerPusher`.
        A downward ray (FLOOR mask) handled by a `CollisionHandlerGravity` provides
        gravity, jumping and automatic stepping up onto stairs, benches and roofs.
        """
        self.player = self.render.attachNewNode("player")
        self.player.setPos(self.START)
        self.bear = Bear(self.player, (0.8, 0.58, 0.35), (0.85, 0.12, 0.18))
        self.walk_phase = 0.0
        self.walk_amt = 0.0

        self.trav = CollisionTraverser("physics")
        self.cTrav = self.trav
        cs = CollisionNode("body")
        cs.addSolid(CollisionSphere(0, 0, 0.95, 0.4))
        cs.setFromCollideMask(WALL)
        cs.setIntoCollideMask(BitMask32.allOff())
        body = self.player.attachNewNode(cs)
        self.pusher = CollisionHandlerPusher()
        self.pusher.setHorizontal(True)
        self.pusher.addCollider(body, self.player)
        self.trav.addCollider(body, self.pusher)
        ray = CollisionNode("feet")
        ray.addSolid(CollisionRay(0, 0, 1.0, 0, 0, -1))
        ray.setFromCollideMask(FLOOR)
        ray.setIntoCollideMask(BitMask32.allOff())
        feet = self.player.attachNewNode(ray)
        self.lifter = CollisionHandlerGravity()
        self.lifter.setGravity(22)
        self.lifter.setMaxVelocity(40)
        self.lifter.setReach(1.0)
        self.lifter.addCollider(feet, self.player)
        self.trav.addCollider(feet, self.lifter)

    def spawn_npcs(self):
        """Create ten bears walking the streets and eight roof watchers who wave from
        the tops of buildings.
        """
        self.walkers = []
        graph = build_graph()
        for _ in range(10):
            b = Bear(self.render, random.choice(FURS), random.choice(SCARVES),
                     dungarees=random.choice(DUNGAREE_COLORS) if random.random() < 0.4 else None)
            self.add_npc_collider(b)
            n = Npc(b, graph=graph)
            n.role = "stroller"
            self.npcs.append(n)
            self.walkers.append(n)
        roof_spots = [(-20, 11, 4.0, 180), (-14, 15, 4.0, 180), (15, 11, 3.6, 180), (20, 15, 3.6, 180),
                      (-17, -13, 3.2, 0), (17, -13, 3.2, 0), (-2.5, 28, 5.5, 180), (-12, 16.5, 4.0, 180)]
        for x, y, z, h in roof_spots:
            b = Bear(self.render, random.choice(FURS), random.choice(SCARVES),
                     dungarees=random.choice(DUNGAREE_COLORS) if random.random() < 0.4 else None)
            self.add_npc_collider(b)
            n = Npc(b, pos=(x, y, z), face=h, mode="post")
            n.role = "roofer"
            self.npcs.append(n)

    # ---- camera / input / HUD ------------------------------------------
    def setup_camera(self):
        """Initialise the follow camera: orbit angles, distance, and a collision segment
        used to pull the camera in front of walls so it never ends up inside buildings.
        """
        self.cam_h, self.cam_p, self.cam_d = 0.0, 18.0, 6.0
        self.cam_seg = CollisionSegment(0, 0, 0, 0, 1, 0)
        cn = CollisionNode("camseg")
        cn.addSolid(self.cam_seg)
        cn.setFromCollideMask(CAMB)
        cn.setIntoCollideMask(BitMask32.allOff())
        self.cam_np = self.render.attachNewNode(cn)
        self.cam_q = CollisionHandlerQueue()
        self.cam_trav = CollisionTraverser("cam")
        self.cam_trav.addCollider(self.cam_np, self.cam_q)
        self.dragging = False
        self.last_mouse = None

    def setup_controls(self):
        """Register keyboard and mouse input: movement keys, jump, reset, help toggle,
        talk (F / Enter), answer keys 1-3, Escape, mouse orbit and zoom wheel.
        """
        self.keys = {k: 0 for k in ("w", "a", "s", "d", "q", "e", "shift",
                                    "arrow_left", "arrow_right", "arrow_up", "arrow_down")}
        for k in self.keys:
            self.accept(k, self.keys.__setitem__, [k, 1])
            self.accept(k + "-up", self.keys.__setitem__, [k, 0])
        self.accept("space", self.jump)
        self.accept("r", self.reset)
        self.accept("escape", self.on_escape)
        self.accept("f", self.try_talk)
        self.accept("p", self.try_puzzle)
        self.accept("enter", self.try_talk)
        for i in range(3):
            self.accept(str(i + 1), self.choose, [i])
        self.accept("f1", self.toggle_help)
        for b, num in (("mouse1", 1), ("mouse3", 3)):
            self.accept(b, self.mouse_event, [True, num])
            self.accept(b + "-up", self.mouse_event, [False, num])
        self.accept("wheel_up", self.zoom, [-1])
        self.accept("wheel_down", self.zoom, [1])

    def setup_hud(self):
        """Create the on-screen text: the controls help in the top-left corner and the
        status line (height, location, carried items) in the bottom-left corner.
        """
        self.help = OnscreenText(
            text=("TEDDY TOWN\nWASD walk   Shift run   Space jump\nQ/E or drag mouse: camera   Wheel: zoom\n"
                  "Doors open by themselves. Press F near a bear or cat to chat (1/2/3)!\nLibrary jigsaw tables: walk up to play, drag pieces with the mouse\n"
                  "Stairs beside the Library and Store lead to the roofs.   R: reset   F1: hide"),
            parent=self.a2dTopLeft, pos=(0.05, -0.08), scale=0.045, fg=(1, 1, 1, 1),
            shadow=(0, 0, 0, 0.8), align=TextNode.ALeft)
        self.info = OnscreenText(text="", parent=self.a2dBottomLeft, pos=(0.05, 0.05), scale=0.05,
                                 fg=(1, 1, 1, 1), shadow=(0, 0, 0, 0.8), align=TextNode.ALeft, mayChange=True)

    def toggle_help(self):
        """Show or hide the controls help text (bound to F1).
        """
        (self.help.hide if not self.help.isHidden() else self.help.show)()

    def mouse_event(self, down, button):
        """Route a mouse button press/release either to the jigsaw game or to the camera.

        In jigsaw mode the left button picks up and drops pieces; otherwise any
        button orbits the camera while it is held.

        Args:
            down: True for a press, False for a release.
            button: 1 for the left button, 3 for the right button.
        """
        if self.jigsaw.active:
            if button == 1:
                (self.jigsaw.mouse_down if down else self.jigsaw.mouse_up)()
            return
        self.set_drag(down)

    def set_drag(self, v):
        """Remember whether the mouse button is held; used to orbit the camera by dragging.

        Args:
            v: True when a mouse button is pressed, False when released.
        """
        self.dragging = v
        self.last_mouse = None

    def zoom(self, d):
        """Move the camera closer or farther away, clamped to 2.5-16 m.

        Args:
            d: -1 to zoom in, +1 to zoom out.
        """
        self.cam_d = max(2.5, min(16, self.cam_d + d * 0.8))

    def jump(self):
        """Make the player jump if they are standing on something.
        """
        if self.jigsaw.active:
            return
        if self.lifter.isOnGround():
            self.lifter.addVelocity(8.5)

    def reset(self):
        """Teleport the player back to the start position and cancel falling speed.
        """
        self.player.setPos(self.START)
        self.lifter.setVelocity(0)


    # ---- dialog ---------------------------------------------------------
    def add_puzzle_station(self, r, lx, u, index):
        """Build one children's jigsaw table in the library and register its puzzle.

        The table is a low colourful table with a puzzle box whose lid shows a
        small preview of the picture, a tent card with the topic name and piece
        count, and a few loose pieces lying around.  The topic comes from
        `self.puzzle_topics`, which is drawn at random every time the game starts,
        and the picture seed from `self.puzzle_seed`, so the pictures are never the
        same twice.  The station is stored in `self.puzzles` for the proximity test.

        Args:
            r: the library's `Room` (furniture placement helper).
            lx, u: room-local position of the table centre.
            index: 0-3; chooses the topic and the grid size (6, 9, 12 or 16 pieces).
        """
        name, painter = TOPICS[self.puzzle_topics[index]]
        seed = self.puzzle_seed + index * 7919
        grid = PUZZLE_GRIDS[index % len(PUZZLE_GRIDS)]
        px, py = r.P(lx, u)
        r.box((0.9, 0.55, 0.25), lx, u, 0.43, 1.0, 0.8, 0.05)
        for a in (-1, 1):
            for b in (-1, 1):
                r.box((0.7, 0.45, 0.2), lx + a * 0.42, u + b * 0.32, 0, 0.06, 0.06, 0.43)
        self.solid((px, py, GZ + 0.25), (0.5, 0.4, 0.25), WALL)
        ztop = GZ + 0.48
        r.box(random.choice(((0.9, 0.3, 0.3), (0.3, 0.55, 0.9), (0.95, 0.75, 0.2), (0.4, 0.75, 0.4))), lx - 0.2, u, 0.48, 0.52, 0.4, 0.07)
        cv = Canvas(64, 48)
        painter(cv, random.Random(seed))
        tex = cv.to_texture("lid")
        cm = CardMaker("lid")
        cm.setFrame(-0.24, 0.24, -0.18, 0.18)
        lid = self.render.attachNewNode(cm.generate())
        lid.setTexture(tex)
        lid.setLightOff()
        bx, by = r.P(lx - 0.2, u)
        lid.setPos(bx, by, ztop + 0.075)
        lid.setHpr(0 if r.f == -1 else 180, -90, 0)
        tx, ty = r.P(lx + 0.27, u + 0.12)
        r.box((0.97, 0.94, 0.8), lx + 0.27, u + 0.12, 0.48, 0.42, 0.02, 0.2)
        h = 0 if r.f == -1 else 180
        self.label(name, (tx, ty + r.f * 0.013, ztop + 0.09), 0.045, h, (0.2, 0.1, 0.05, 1), parent=self.render)
        self.label("%d pieces" % (grid[0] * grid[1]), (tx, ty + r.f * 0.013, ztop + 0.03), 0.035, h,
                   (0.45, 0.3, 0.15, 1), parent=self.render)
        for k in range(3):
            r.box(random.choice(GOODS), lx + 0.1 + 0.13 * k, u - 0.25 + 0.04 * k, 0.48, 0.08, 0.08, 0.012)
        self.puzzles.append(PuzzleStation(name, painter, seed, grid, (px, py, GZ), tex))

    def setup_jigsaw(self):
        """Create the (hidden) jigsaw game-mode controller."""
        self.jigsaw = Jigsaw(self)

    def jig_task(self, task):
        """Per-frame task that runs the jigsaw mode (paw, held piece, snapping animation, confetti).

        Args:
            task: Panda3D task object.

        Returns:
            `task.cont`.
        """
        self.jigsaw.update(min(ClockObject.getGlobalClock().getDt(), 0.05), task.time)
        return task.cont

    def nearest_puzzle(self, pp, radius):
        """Return the closest jigsaw station within `radius` metres of `pp` on the same floor level, or None."""
        best, bd = None, radius * radius
        for st in self.puzzles:
            d2 = (st.pos[0] - pp.x) ** 2 + (st.pos[1] - pp.y) ** 2
            if d2 < bd and abs(pp.z - st.pos[2]) < 1.5:
                best, bd = st, d2
        return best

    def puzzle_proximity(self, pp):
        """Switch to jigsaw mode when the bear stands close enough to a puzzle table.

        A table "arms" itself when the bear is farther than 2.8 m away and fires
        when the bear comes within 1.45 m (the table's collision box keeps the
        bear about 0.9 m from the centre).  Disarming after use prevents the mode
        from re-entering immediately after leaving the puzzle.

        Args:
            pp: the player's position.
        """
        if self.jigsaw.active or self.talking:
            return
        for st in self.puzzles:
            d = math.hypot(pp.x - st.pos[0], pp.y - st.pos[1])
            if d > 2.8:
                st.armed = True
            elif d < 1.45 and st.armed and abs(pp.z - st.pos[2]) < 1.5:
                self.enter_jigsaw(st)
                return

    def try_puzzle(self):
        """Key P: start the nearest puzzle if the bear is within 2.6 m of a table."""
        if self.jigsaw.active or self.talking:
            return
        st = self.nearest_puzzle(self.player.getPos(), 2.6)
        if st:
            self.enter_jigsaw(st)

    def enter_jigsaw(self, station):
        """Freeze the 3D game and open the jigsaw overlay for `station`."""
        station.armed = False
        self.dragging = False
        self.hint.setText("")
        self.jigsaw.start(station)

    def setup_dialog(self):
        """Create the dialog interface: a "Press F" hint above the screen bottom, a
        dark panel with the speaker's name and wrapped text, and three answer buttons.
        The panel starts hidden.
        """
        self.near = None
        self.cur = []
        self.hint = OnscreenText(text="", parent=self.a2dBottomCenter, pos=(0, 0.3), scale=0.055,
                                 fg=(1, 1, 0.6, 1), shadow=(0, 0, 0, 1), mayChange=True)
        self.dlg = DirectFrame(parent=self.a2dBottomCenter, frameColor=(0.12, 0.08, 0.05, 0.9),
                               frameSize=(-1.15, 1.15, 0, 0.66), pos=(0, 0, 0.04))
        self.dlg_name = OnscreenText(parent=self.dlg, text="", pos=(-1.1, 0.58), scale=0.055,
                                     fg=(1, 0.85, 0.4, 1), align=TextNode.ALeft, mayChange=True)
        self.dlg_text = OnscreenText(parent=self.dlg, text="", pos=(-1.1, 0.49), scale=0.05,
                                     fg=(1, 1, 1, 1), align=TextNode.ALeft, wordwrap=42, mayChange=True)
        self.dlg_btns = []
        for i in range(3):
            b = DirectButton(parent=self.dlg, text="", scale=0.045, pos=(-1.1, 0, 0.3 - i * 0.1),
                             text_align=TextNode.ALeft, text_fg=(1, 1, 1, 1),
                             frameColor=(0.4, 0.25, 0.12, 0.95), relief=DGG.FLAT,
                             frameSize=(-0.5, 48, -0.6, 1.5), command=self.choose, extraArgs=[i],
                             clickSound=None, rolloverSound=None)
            self.dlg_btns.append(b)
        self.dlg.hide()

    def ctx(self):
        """Collect facts about the current situation for use in dialog text.

        Returns:
            dict with `greet` (good morning/afternoon/evening from the real clock),
            `place` (the building the player is in, or "town"), `held` (a sentence
            fragment listing carried items) and `coat` (the colour of a cat being
            talked to).
        """
        hour = time.localtime().tm_hour
        greet = "Good morning" if hour < 12 else ("Good afternoon" if hour < 18 else "Good evening")
        names = [ITEM_NAMES[i] for i in self.items]
        held = names[0] if len(names) == 1 else (", ".join(names[:-1]) + " and " + names[-1] if names else "")
        return {"greet": greet, "place": self.place.lower() if self.place != "outside" else "town", "held": held,
                "coat": getattr(self.talking, "coat_name", "")}

    def update_hint(self, pp):
        """Find the nearest bear or cat (within 2.8 m, roughly the same floor level) and
        show "Press F to talk to ..." or a short "You received ..." message.

        Args:
            pp: the player's position.
        """
        if self.talking or self.jigsaw.active:
            self.hint.setText("")
            return
        best, bd = None, 2.8 ** 2
        for n in self.npcs:
            rp = n.bear.root.getPos()
            d2 = (rp.x - pp.x) ** 2 + (rp.y - pp.y) ** 2
            if d2 < bd and abs(rp.z - pp.z) < 2.0:
                best, bd = n, d2
        self.near = best
        if ClockObject.getGlobalClock().getFrameTime() < self.toast_until:
            self.hint.setText(self.toast)
        elif best:
            self.hint.setText("Press F to talk to %s (%s)" % (best.name, ROLE_TITLES.get(best.role, "Bear")))
        else:
            st = self.nearest_puzzle(pp, 4.0)
            self.hint.setText(("Jigsaw puzzle: %s - step closer to play (or press P)" % st.topic) if st else "")

    def try_talk(self):
        """Start a conversation with the nearest NPC, or pick the first answer when a
        dialog is already open.

        The first node is chosen from the context: a roof watcher answers differently
        when you are on the roof, walkers comment on things you carry, and NPCs you
        already met greet you as a returning visitor.
        """
        if self.jigsaw.active:
            return
        if self.talking:
            self.choose(0)  # Enter / F picks the first answer while chatting
            return
        n = self.near
        if not n:
            return
        self.talking = n
        n.freeze = True
        tree = DIALOG[n.role]
        c = self.ctx()
        on_roof = self.player.getZ() > 2.5
        if n.role == "roofer" and on_roof and "roof" in tree:
            start = "roof"
        elif c["held"] and "held" in tree:
            start = "held"
        elif n.visits > 0 and "again" in tree:
            start = "again"
        else:
            start = "start"
        n.visits += 1
        self.dlg_name.setText("%s - %s" % (n.name, ROLE_TITLES.get(n.role, "Bear")))
        self.dlg.show()
        self.show_node(start)

    def show_node(self, node):
        """Display one dialog node: speaker text (with context values filled in) and
        the three answer buttons.

        Args:
            node: key of the node within the speaker's role dialog tree.
        """
        n = self.talking
        text, choices = DIALOG[n.role][node]
        self.cur = choices
        self.dlg_text.setText(text.format(**self.ctx()))
        for i, b in enumerate(self.dlg_btns):
            b["text"] = "%d.  %s" % (i + 1, choices[i][0])

    def choose(self, i):
        """Handle the player's answer.

        May give an item (action "give:<item>"), resolve a conditional link
        ("?name" -> name_held / name_none depending on carried items), then either
        continues with the next node or ends the conversation.

        Args:
            i: index 0-2 of the chosen answer.
        """
        if not self.talking:
            return
        label, nxt, action = self.cur[i]
        if action and action.startswith("give:"):
            item = action[5:]
            if item not in self.items:
                self.items.append(item)
                self.toast = "You received %s!" % ITEM_NAMES[item]
                self.toast_until = ClockObject.getGlobalClock().getFrameTime() + 3.0
        if nxt is None:
            self.end_talk()
            return
        if nxt.startswith("?"):
            nxt = nxt[1:] + ("_held" if self.items else "_none")
        self.show_node(nxt)

    def end_talk(self):
        """Close the dialog panel and let the NPC go back to what it was doing.
        """
        if self.talking:
            self.talking.freeze = False
        self.talking = None
        self.dlg.hide()

    def on_escape(self):
        """Escape key: close an open dialog, otherwise quit the game.
        """
        if self.jigsaw.active:
            self.jigsaw.stop()
        elif self.talking:
            self.end_talk()
        else:
            sys.exit()

    # ---- tasks ----------------------------------------------------------
    def move_task(self, task):
        """Per-frame task that moves the player and animates their bear.

        Reads the keys, rotates the camera, moves the player relative to the camera
        direction (not while talking), smoothly turns the bear to the movement
        direction, plays walk/jump animation and respawns the player if they fall
        out of the world.

        Args:
            task: Panda3D task object (provides `time`).

        Returns:
            `task.cont` so the task keeps running.
        """
        dt = min(ClockObject.getGlobalClock().getDt(), 0.05)
        k = self.keys
        self.cam_h += (k["q"] - k["e"] + k["arrow_left"] - k["arrow_right"]) * 90 * dt
        self.cam_p += (k["arrow_up"] - k["arrow_down"]) * 50 * dt
        if self.dragging and not self.jigsaw.active and self.mouseWatcherNode.hasMouse():
            mx, my = self.mouseWatcherNode.getMouseX(), self.mouseWatcherNode.getMouseY()
            if self.last_mouse:
                self.cam_h -= (mx - self.last_mouse[0]) * 120
                self.cam_p -= (my - self.last_mouse[1]) * 80
            self.last_mouse = (mx, my)
        self.cam_p = max(3, min(80, self.cam_p))

        hr = math.radians(self.cam_h)
        fw, rt = Vec3(-math.sin(hr), math.cos(hr), 0), Vec3(math.cos(hr), math.sin(hr), 0)
        mv = fw * (k["w"] - k["s"]) + rt * (k["d"] - k["a"])
        if self.talking or self.jigsaw.active:
            mv = Vec3(0, 0, 0)
        moving = mv.length() > 0.01
        speed = 8.0 if k["shift"] else 4.5
        if moving:
            mv.normalize()
            self.player.setPos(self.player.getPos() + mv * speed * dt)
            want = math.degrees(math.atan2(-mv.x, mv.y))
            cur = self.bear.root.getH()
            self.bear.root.setH(cur + ((want - cur + 180) % 360 - 180) * min(1.0, dt * 12))
            self.walk_phase += dt * speed * 1.7
        self.walk_amt += ((1.0 if moving else 0.0) - self.walk_amt) * min(1.0, dt * 10)
        if self.lifter.isOnGround():
            self.bear.animate(self.walk_phase if moving else task.time * 2, self.walk_amt)
        else:
            self.bear.animate(task.time * 14, 0.8)

        if self.player.getZ() < -10:
            self.reset()
        return task.cont

    def npc_task(self, task):
        """Per-frame task that updates every NPC and cat, the automatic doors, the
        status line and the talk hint.

        Args:
            task: Panda3D task object.

        Returns:
            `task.cont`.
        """
        dt = min(ClockObject.getGlobalClock().getDt(), 0.05)
        pp = self.player.getPos()
        for n in self.npcs:
            n.update(dt, task.time, pp)
            if hasattr(n.bear, "set_outdoor"):                       # bears' eye colour follows the light
                n.bear.set_outdoor(not self.indoors(n.bear.root.getPos()))
        self.bear.set_outdoor(not self.indoors(pp))
        pts = [pp] + [w.bear.root.getPos() for w in self.walkers]
        for d in self.doors:
            d.update(dt, pts)
        where = ""
        self.place = "outside"
        for name, cx, cy, w, d, h in self.buildings:
            if abs(pp.x - cx) < w / 2 and abs(pp.y - cy) < d / 2 and pp.z < h - 0.5:
                where = "   |   Inside: " + name.title()
                self.place = name.title()
        carry = ("   |   Carrying: " + ", ".join(self.items)) if self.items else ""
        self.info.setText("Height: %.1f m%s%s" % (max(0, pp.z), where, carry))
        self.update_hint(pp)
        self.puzzle_proximity(pp)
        return task.cont

    def cam_task(self, task):
        """Per-frame task that places the third-person camera behind the player.

        The camera sits at the orbit distance from the player's head.  A collision
        segment is cast from the head towards the wished camera position; if it hits a
        wall or ceiling, the camera is moved to just in front of that surface.

        Args:
            task: Panda3D task object.

        Returns:
            `task.cont`.
        """
        tgt = self.player.getPos() + Vec3(0, 0, 1.5)
        hr, pr = math.radians(self.cam_h), math.radians(self.cam_p)
        view = Vec3(-math.sin(hr) * math.cos(pr), math.cos(hr) * math.cos(pr), -math.sin(pr))
        desired = tgt - view * self.cam_d
        self.cam_seg.setPointA(Point3(tgt))
        self.cam_seg.setPointB(Point3(desired))
        self.cam_trav.traverse(self.render)
        if self.cam_q.getNumEntries() > 0:
            self.cam_q.sortEntries()
            p = self.cam_q.getEntry(0).getSurfacePoint(self.render)
            back = tgt - p
            back.normalize()
            desired = p + back * 0.4
        desired.z = max(desired.z, 0.3)
        self.camera.setPos(desired)
        self.camera.lookAt(tgt)
        return task.cont


if __name__ == "__main__":
    TeddyTown().run()
