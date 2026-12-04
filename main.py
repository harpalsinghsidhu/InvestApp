import json
import os
import random 
import time 

from kivy.app import App
from kivy.clock import Clock 
from kivy.core.window import Window 
from kivy.graphics import Color, Line, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button 
from kivy.uix.label import Label 
from kivy.uix.widget import Widget 

Window.clearcolor = (0, 0, 0, 1)


class Tower(Widget):
    """layers: list of [bool, bool, bool], bottom first. True = block present."""
    
    def __init__(self, **kw):
        super().__init__(**kw)
        self.layers = []
        self.ghosts = []       # removed blocks falling: [x, y, alpha]
        self.glow = None       # newly placed block: [layer, slot, strength]
        self.collapsed = False 
        Clock.schedule_interval(self.draw, 1 / 30)
        
    def count(self):
        return sum(sum(layer) for layer in self.layers)
        
    def geometry(self):
        tw = min(self.width * 0.7, dp(300))
        bw = tw / 3
        bh = min(bw * 0.6, self.height * 0.95 / max(len(self.layers), 1))
        return self.center_x - tw / 2, self.y + dp(8), bw, bh
        
    def add(self):
        self.collapsed = False
        if self.layers and not all(self.layers[-1]):
            i = len(self.layers) - 1
            s = self.layers[i].index(False)
        else:
            self.layers.append([False] * 3)
            i, s = len(self.layers) - 1, 0
        self.layers[i][s] = True
        self.glow = [i, s, 1.0]
        
    def remove(self):
        if not self.count():
            return False
        # pull from the middle of the tower when possible, so a gap shows
        low = [i for i in range(len(self.layers) - 1) if any(self.layers[i])]
        i = random.choice(low) if low else len(self.layers) - 1
        slots = [s for s in range(3) if self.layers[i][s]]
        s = 1 if 1 in slots else random.choice(slots)
        self.layers[i][s] = False
        x, y, bw, bh = self.geometry()
        self.ghosts.append([x + s * bw, y + i * bh, 1.0])
        self.layers = [l for l in self.layers if any(l)]  # tower settles
        if not self.count():
            self.collapsed = True
        return True
        
    def draw(self, dt):
        x0, y0, bw, bh = self.geometry()
        if self.glow:
            self.glow[2] -= dt * 1.2
            if self.glow[2] <= 0:
                self.glow = None
        for g in self.ghosts:
            g[1] -= dp(220) * dt
            g[2] -= dt * 1.5
        self.ghosts = [g for g in self.ghosts if g[2] > 0]
        self.canvas.clear()
        with self.canvas:
            for i, layer in enumerate(self.layers):
                for s, on in enumerate(layer):
                    if not on:
                        continue 
                    glow = self.glow[2] if self.glow and self.glow[:2] == [i, s] else 0
                    x, y = x0 + s * bw + 1, y0 + i * bh + 1
                    # odd layers a touch brighter to hint the alternating direction
                    Color(1, 1, 1, (0.07 if i % 2 == 0 else 0.13) + 0.5 * glow)
                    Rectangle(pos=(x, y), size=(bw - 2, bh - 2))
                    Color(1, 1, 1, 0.55 + 0.45 * glow)
                    Line(rectangle=(x, y, bw - 2, bh - 2), width=1)
            for gx, gy, a in self.ghosts:
                Color(0.85, 0, 0, a * 0.35)
                Rectangle(pos=(gx + 1, gy + 1), size=(bw - 2, bh - 2))
                Color(0.85, 0, 0, a)
                Line(rectangle=(gx + 1, gy + 1, bw - 2, bh - 2), width=1.2)
                
                
class HabitTowerApp(App):
    def build(self):
        self.path = os.path.join(self.user_data_dir, "tower.json")
        self.best = 0
        self.log = []
        
        root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        self.head = Label(size_hint_y=None, height=dp(56), font_size=dp(22))
        self.tower = Tower()
        self.log_label = Label(size_hint_y=None, height=dp(80), font_size=dp(13),
                               color=(1, 1, 1, 0.45))
        row = BoxLayout(size_hint_y=None, height=dp(70), spacing=dp(12))
        for text, color, fn in (("GOOD", (1, 1, 1, 1), self.good),
                                ("BAD", (0.85, 0, 0, 1), self.bad)):
            row.add_widget(Button(text=text, color=color, font_size=dp(22),
                                  background_normal="", background_color=(0.09, 0.09, 0.09, 1),
                                  on_release=fn))
        for w in (self.head, self.tower, self.log_label, row):
            root.add_widget(w)
            
        self.load()
        self.refresh()
        return root
        
    def good(self, *_):
        self.tower.add()
        self.best = max(self.best, self.tower.count())
        self.note("+ good")
        
    def bad(self, *_):
        if self.tower.remove():
            self.note("- bad")
            
    def note(self, text):
        self.log.append("%s  %s" % (time.strftime("%d %b %H:%M"), text))
        self.log = self.log[-20:]
        self.refresh()
        self.save()
        
    def refresh(self):
        left = "COLLAPSED" if self.tower.collapsed else "Height %d" % self.tower.count()
        self.head.text = "%s     Best %d" % (left, self.best)
        self.log_label.text = "\n".join(self.log[-4:])
        
    def save(self, *_):
        try:
            with open(self.path, "w") as f:
                json.dump({"layers": self.tower.layers, "best": self.best,
                           "log": self.log, "collapsed": self.tower.collapsed}, f)
        except OSError:
            pass 
            
    def load(self):
        try:
            with open(self.path) as f:
                d = json.load(f)
            self.tower.layers = d.get("layers", [])
            self.tower.collapsed = d.get("collapsed", False)
            self.best = d.get("best", 0)
            self.log = d.get("log", [])
        except (OSError, ValueError):
            pass 
            
    def on_stop(self):
        self.save()
        
        
if __name__ == "__main__":
    HabitTowerApp().run()
    
                    
