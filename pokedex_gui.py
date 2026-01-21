# pokedex_gui.py
import json
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
from PIL import Image, ImageTk
import threading
import time
import sys
import platform
import queue
import queue
from tts_manager import TTSManager

# Try to import pygame for audio
try:
    import pygame
    pygame.mixer.init()
    CAN_PLAY_AUDIO = True
except ImportError:
    CAN_PLAY_AUDIO = False
    print("Pygame library not found. Audio playback will be disabled. To enable audio, run: pip install pygame", file=sys.stderr)


BASE = Path(__file__).parent
ASSETS = BASE / "assets"

# Optional sound support (Windows)
use_winsound = False
if platform.system() == "Windows":
    try:
        import winsound
        use_winsound = True
    except ImportError:
        use_winsound = False

# --- TTS Setup ---
tts_manager = TTSManager()

def load_json(name):
    path = BASE / name
    if not path.exists():
        messagebox.showerror("Error", f"Required data file not found: {name}")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        messagebox.showerror("Error", f"Error decoding {name}: {e}")
        return None

# Load JSON files
pokedex_raw = load_json("pokedex.json") or []
types_data = load_json("types.json") or []
items_data = load_json("items.json") or []
moves_data = load_json("moves.json") or []

# Normalize pokedex to list and create lookups
pokedex = list(pokedex_raw) if isinstance(pokedex_raw, list) else []
pokedex_by_id = {p['id']: p for p in pokedex}

# Create moves lookup by type
moves_by_type = {}
for move in moves_data:
    move_type = move.get("type")
    if move_type:
        if move_type not in moves_by_type:
            moves_by_type[move_type] = []
        moves_by_type[move_type].append(move)

# Helper: name and types extraction
def get_name(p):
    n = p.get("name")
    if isinstance(n, dict):
        return n.get("english") or next(iter(n.values()))
    return n or p.get("species") or f"#{p.get('id','?')}"

def get_types(p):
    return p.get("type", [])

def image_path_by_id(folder, pid):
    return str(BASE / "images" / folder / f"{int(pid):03}.png")

def get_images(p):
    pid = p.get("id")
    hires = image_path_by_id("hires", pid) if pid else None
    sprite = image_path_by_id("sprites", pid) if pid else None
    thumb = image_path_by_id("thumbnails", pid) if pid else None
    return hires, sprite, thumb

# Type effectiveness logic
type_lookup = {t.get("english"): t for t in types_data if t.get("english")}

def calc_multipliers(def_types):
    multipliers = {}
    for atk_name, atk_data in type_lookup.items():
        m = 1.0
        for d in def_types:
            if d in atk_data.get("no_effect", []): m *= 0.0
            elif d in atk_data.get("effective", []): m *= 2.0
            elif d in atk_data.get("ineffective", []): m *= 0.5
        multipliers[atk_name] = m
    return multipliers

def summarize_effects(def_types):
    if not type_lookup: return [], [], []
    mults = calc_multipliers(def_types)
    weak = sorted([f"{t} ({mults[t]:g}x)" for t, m in mults.items() if m >= 2.0])
    resist = sorted([f"{t} ({mults[t]:g}x)" for t, m in mults.items() if 0 < m < 1.0])
    immune = sorted([t for t, m in mults.items() if m == 0.0])
    return weak, resist, immune

# Sort pokedex and init index
pokemon_list = sorted(pokedex, key=lambda x: x.get("id", 0))
index = 0

# --- UI Setup ---
root = tk.Tk()
root.title("Ash's Talking Pokédex")
root.geometry("700x900")
root.configure(bg="#c91b1b")

device = tk.Frame(root, bg="#c91b1b", bd=6, relief="raised")
device.pack(padx=10, pady=10, fill="both", expand=True)

# --- LAYOUT CORRECTION: Place LEDs at the top-left ---
led_canvas = tk.Canvas(device, width=140, height=25, bg="#c91b1b", highlightthickness=0)
led_canvas.pack(anchor="w", padx=20, pady=5)
# --- END OF LAYOUT CORRECTION ---

screen_border = tk.Frame(device, bg="black", bd=6)
screen_border.pack(padx=12, pady=(0, 12), fill="both", expand=True)

screen = tk.Frame(screen_border, bg="#0b0b0b")
screen.pack(fill="both", expand=True)

top_bar = tk.Frame(screen, bg="#0b0b0b")
top_bar.pack(fill='x', pady=(8,0))

name_var = tk.StringVar()
lbl_name = tk.Label(top_bar, textvariable=name_var, font=("Helvetica", 20, "bold"), bg="#0b0b0b", fg="#fff")
lbl_name.pack(side="left", expand=True)

play_cry_button = tk.Button(top_bar, text="🔊", font=("Arial", 14), bg="#333", fg="white", relief="flat", borderwidth=0)
if CAN_PLAY_AUDIO:
    play_cry_button.pack(side="right", padx=(0, 20))

content = tk.Frame(screen, bg="#0b0b0b")
content.pack(fill="both", expand=True, padx=10, pady=8)

art_frame = tk.Frame(content, bg="#111", width=280, height=280)
art_frame.pack(side="left", padx=8, pady=4, anchor='n')
art_frame.pack_propagate(False)
art_label = tk.Label(art_frame, bg="#111")
art_label.pack(expand=True)

info_col = tk.Frame(content, bg="#0b0b0b")
info_col.pack(side="right", fill="both", expand=True, padx=8)

type_frame = tk.Frame(info_col, bg="#0b0b0b")
type_frame.pack(pady=(4,6), fill='x')

notebook = ttk.Notebook(info_col)
notebook.pack(fill="both", expand=True, pady=6)

style = ttk.Style()
if 'clam' in style.theme_names():
    style.theme_use('clam')
style.configure("TNotebook", background="#0b0b0b", borderwidth=0)
style.configure("TNotebook.Tab", padding=[10, 5], borderwidth=0)
style.map("TNotebook.Tab",
          background=[('selected', '#c91b1b'), ('!selected', '#333')],
          foreground=[('selected', 'white'), ('!selected', 'white')])

tab1 = tk.Frame(notebook, bg="#111")
tab2 = tk.Frame(notebook, bg="#111")
tab3 = tk.Frame(notebook, bg="#111")
notebook.add(tab1, text="Info")
notebook.add(tab2, text="Stats & Effects")
notebook.add(tab3, text="Moves")

info_text = tk.Text(tab1, bg="#111", fg="#fff", wrap="word", bd=0, font=("Arial", 10))
info_text.pack(fill="both", expand=True, padx=5, pady=5)

stats_effects_text = tk.Text(tab2, bg="#111", fg="#fff", wrap="word", bd=0, font=("Arial", 10))
stats_effects_text.pack(fill="both", expand=True, padx=5, pady=5)

moves_text = tk.Text(tab3, bg="#111", fg="#fff", wrap="word", bd=0, font=("Arial", 10))
moves_text.pack(fill="both", expand=True, padx=5, pady=5)

controls = tk.Frame(device, bg="#c91b1b")
controls.pack(padx=10, pady=(6,8), fill="x")

search_entry = ttk.Entry(controls, width=30)
search_entry.pack(side="left", padx=(6,6))
search_button = ttk.Button(controls, text="Search")
search_button.pack(side="left")

prev_btn = ttk.Button(controls, text="<< Prev")
prev_btn.pack(side="left", padx=6)
next_btn = ttk.Button(controls, text="Next >>")
next_btn.pack(side="left", padx=6)

items_frame = tk.Frame(device, bg="#111", height=80)
items_frame.pack(padx=12, pady=(4,10), fill="x", side="bottom")
items_canvas = tk.Canvas(items_frame, bg="#111", height=60, highlightthickness=0)
items_canvas.pack(fill="x", expand=True, side=tk.TOP)
hbar = ttk.Scrollbar(items_frame, orient=tk.HORIZONTAL, command=items_canvas.xview)
hbar.pack(side=tk.BOTTOM, fill=tk.X)
items_canvas.config(xscrollcommand=hbar.set)

# --- Functions ---
item_info_window = None
currently_displayed_item_id = None

def speak_description(p):
    """Queues the Pokémon's description to be read aloud."""
    desc = p.get("description", "No description available.")
    name = get_name(p)
    species = p.get("species", "")
    
    if species:
        text = f"{name}. The {species}. {desc}"
    else:
        text = f"{name}. {desc}"
    
    tts_manager.speak(text)

def load_image_safe(path, size=None):
    try:
        img = Image.open(path).convert("RGBA")
        if size:
            resample = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
            img = img.resize(size, resample)
        return ImageTk.PhotoImage(img)
    except Exception as e:
        print(f"Failed to load image {path}: {e}")
        return None

def update_ui(p):
    pokemon_id = p.get('id')
    name_var.set(f"#{pokemon_id:03}  {get_name(p)}")

    # Always enable the button for TTS, no longer depends on CAN_PLAY_AUDIO or files
    play_cry_button.config(command=lambda: speak_description(p))

    hires, sprite, thumb = get_images(p)
    art_img = None
    for path in (hires, sprite, thumb):
        if path and Path(path).exists():
            art_img = load_image_safe(path, (260, 260))
            if art_img: break

    if not art_img:
        from PIL import ImageDraw
        img = Image.new("RGBA", (260,260), (30,30,30,255))
        draw = ImageDraw.Draw(img)
        draw.line((20,20,240,240), fill="red", width=12)
        draw.line((240,20,20,240), fill="red", width=12)
        art_img = ImageTk.PhotoImage(img)
    art_label.config(image=art_img)
    art_label.image = art_img

    for child in type_frame.winfo_children(): child.destroy()
    types = get_types(p)
    for t in types:
        lbl = tk.Label(type_frame, text=t, bg="#222", fg="white", font=("Arial", 10, "bold"), bd=2, relief="groove", padx=6, pady=2)
        lbl.pack(side="left", padx=4)

    info_text.config(state="normal")
    info_text.delete("1.0", "end")
    info_text.insert("end", f"Species: {p.get('species', 'N/A')}\n\n")
    info_text.insert("end", f"Description:\n{p.get('description', 'N/A')}\n\n")
    profile = p.get('profile', {})
    if profile:
        info_text.insert("end", "Profile:\n")
        info_text.insert("end", f"  Height: {profile.get('height', '?')}\n")
        info_text.insert("end", f"  Weight: {profile.get('weight', '?')}\n")
    evolution = p.get('evolution', {})
    if evolution:
        info_text.insert("end", "\nEvolution:\n")
        if 'prev' in evolution:
            prev_id, reason = evolution['prev']
            prev_p = pokedex_by_id.get(int(prev_id))
            if prev_p: info_text.insert("end", f"  Evolves from: {get_name(prev_p)} ({reason})\n")
        if 'next' in evolution:
            for next_evo in evolution['next']:
                next_id, reason = next_evo
                next_p = pokedex_by_id.get(int(next_id))
                if next_p: info_text.insert("end", f"  Evolves to: {get_name(next_p)} ({reason})\n")
    info_text.config(state="disabled")

    stats_effects_text.config(state="normal")
    stats_effects_text.delete("1.0", "end")
    base = p.get('base', {})
    if base:
        stats_effects_text.insert("end", "Base Stats:\n")
        for stat, value in base.items():
            stats_effects_text.insert("end", f"  {stat:<12}: {value}\n")
    if type_lookup and types:
        weak, resist, immune = summarize_effects(types)
        stats_effects_text.insert("end", "\nType Effectiveness:\n")
        if immune: stats_effects_text.insert("end", "  Immune to: " + ", ".join(immune) + "\n")
        if weak: stats_effects_text.insert("end", "  Weak against: " + ", ".join(weak) + "\n")
        if resist: stats_effects_text.insert("end", "  Resists: " + ", ".join(resist) + "\n")
    stats_effects_text.config(state="disabled")

    moves_text.config(state="normal")
    moves_text.delete("1.0", "end")
    moves_text.insert("end", "Possible Moves (by Type):\n\n")
    found_moves = False
    for t in types:
        if t in moves_by_type:
            found_moves = True
            moves_text.insert("end", f"--- {t} Moves ---\n")
            for move in sorted(moves_by_type[t], key=lambda m: m.get('ename', '')):
                moves_text.insert("end", f"{move.get('ename', '?')} (Pwr: {move.get('power', 'N/A')}, Acc: {move.get('accuracy', 'N/A')})\n")
            moves_text.insert("end", "\n")
    if not found_moves:
        moves_text.insert("end", "No moves data available for this Pokémon's types.")
    moves_text.config(state="disabled")
    
    # Auto-read description on navigation
    speak_description(p)

def close_item_window(event=None):
    global item_info_window, currently_displayed_item_id
    if item_info_window and item_info_window.winfo_exists():
        item_info_window.destroy()
    item_info_window = None
    currently_displayed_item_id = None

def show_item_info(item):
    global item_info_window, currently_displayed_item_id
    item_id = item.get("id")
    if item_info_window and item_info_window.winfo_exists() and item_id == currently_displayed_item_id:
        close_item_window()
        return
    close_item_window()

    name_obj = item.get('name', {})
    item_name = name_obj.get('english', 'Unknown Item') if isinstance(name_obj, dict) else name_obj
    description = item.get('description', 'No description available.')
    
    item_info_window = tk.Toplevel(root)
    item_info_window.title("Item Info")
    item_info_window.configure(bg="#222")
    item_info_window.resizable(False, False)
    item_info_window.transient(root)

    root.update_idletasks()
    root_x, root_y = root.winfo_x(), root.winfo_y()
    root_width, root_height = root.winfo_width(), root.winfo_height()
    win_width, win_height = 350, 250
    x = root_x + (root_width // 2) - (win_width // 2)
    y = root_y + (root_height // 2) - (win_height // 2)
    item_info_window.geometry(f'{win_width}x{win_height}+{x}+{y}')

    frame = tk.Frame(item_info_window, bg="#222", padx=10, pady=10)
    frame.pack(fill="both", expand=True)

    if item_id:
        path = BASE / "images" / "items" / f"{item_id}.png"
        if path.exists():
            item_info_window.photo = load_image_safe(str(path), (64, 64))
            img_label = tk.Label(frame, image=item_info_window.photo, bg="#222")
            img_label.pack(pady=5)

    title_label = tk.Label(frame, text=item_name, font=("Helvetica", 14, "bold"), fg="white", bg="#222")
    title_label.pack(pady=(0, 10))
    desc_label = tk.Label(frame, text=description, fg="white", bg="#222", wraplength=320, justify="left")
    desc_label.pack(fill="both", expand=True)
    currently_displayed_item_id = item_id

def populate_items():
    items_canvas.delete("all")
    x = 10
    items_canvas.images = [] 
    for item in items_data:
        item_id = item.get("id")
        if not item_id: continue
        
        path = BASE / "images" / "items" / f"{item_id}.png"
        if path.exists():
            img = load_image_safe(str(path), (40, 40))
            if img:
                img_id = items_canvas.create_image(x, 10, image=img, anchor="nw")
                items_canvas.tag_bind(img_id, "<Button-1>", lambda event, current_item=item: show_item_info(current_item))
                items_canvas.images.append(img)
                x += 50
    items_canvas.config(scrollregion=items_canvas.bbox("all"))

def on_search(event=None):
    q = search_entry.get().strip().lower()
    if not q: return
    for i, p in enumerate(pokemon_list):
        if q == str(p.get("id")) or q == get_name(p).lower():
            show_index(i)
            return
    messagebox.showinfo("Not Found", "Pokémon not found. Try exact English name or ID.")

def navigate(delta):
    show_index(index + delta)

def show_index(new_index):
    global index
    if not pokemon_list: return
    index = new_index % len(pokemon_list)
    update_ui(pokemon_list[index])

search_button.config(command=on_search)
root.bind('<Return>', on_search)
prev_btn.config(command=lambda: navigate(-1))
next_btn.config(command=lambda: navigate(1))

led_state = False
def draw_leds():
    led_canvas.delete("all")
    colors = ("#66ff66", "#ffff66", "#ff6666")
    for i, col in enumerate(colors):
        fill = col if led_state else "#333"
        led_canvas.create_oval(10 + i*40, 2, 22 + i*40, 14, fill=fill, outline="#111")

def led_blink_loop():
    global led_state
    while True:
        led_state = not led_state
        try:
            led_canvas.after(0, draw_leds)
        except tk.TclError: return
        time.sleep(0.6)

def startup_sequence():
    soundfile = ASSETS / "pokedex_start.wav"
    if use_winsound and soundfile.exists():
        threading.Thread(target=lambda: winsound.PlaySound(str(soundfile), winsound.SND_FILENAME), daemon=True).start()
    name_var.set("...Booting...")
    time.sleep(0.6)
    
    if pokemon_list: show_index(0)
    else: name_var.set("No Pokémon Data Loaded")
    
    threading.Thread(target=led_blink_loop, daemon=True).start()


# --- Main ---
populate_items()


for widget in [device, screen_border, screen, content, art_frame, art_label, info_col, type_frame, tab1, tab2, tab3, info_text, stats_effects_text, moves_text, controls]:
    widget.bind("<Button-1>", close_item_window)

threading.Thread(target=startup_sequence, daemon=True).start()
root.mainloop()