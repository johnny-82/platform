# DOS Platformer - Keyboard Debug Status
**Data**: 2026-01-24
**Stato**: Keyboard handler timeout non funziona - investigazione in corso

## Problema Principale
Quando si tiene premuto un tasto (es. UP), dopo ~20 secondi il quadrato indicatore diventa grigio (rilascia il tasto), ma **senza che il timeout lo rilasci**. Il timeout dovrebbe visibilmente attivare un quadratino rosso sullo schermo, che non appare mai.

## Log Diagnostico Recente
```
=== KEYBOARD DEBUG LOG ===
Total INT9 events: 53

  #  1: RELEASE 0xB9 (key 0x39)
  #  2: PRESS   0x2A
  #  3: PRESS   0x48
  ...
  # 53: PRESS   0x01
```

**Osservazione chiave**:
- 86Box invia **ENTRAMBI** 0x2A (Shift LEFT) e 0x48 (UP) quando premi freccia UP
- Talvolta manca il RELEASE 0xC8 (UP release) - il tasto rimane stucco
- Il tasto si sblocca da solo dopo ~20 secondi (non dovrebbe essere il timeout a 1 frame!)

## Timeout Non Funziona
- `timeout_call_count` dovrebbe contare quante volte `update_keyboard_timeouts()` è chiamata
- Nel KEYLOG.TXT **non appare** la riga "Timeout calls: XXX"
- Il quadratino rosso per `last_timeout_release` **non compare mai**
- Il tasto rimane bloccato per 20 secondi, poi magicamente si rilascia

**Ipotesi**:
1. La variabile globale `timeout_call_count` non viene linkdata correttamente
2. Oppure `update_keyboard_timeouts()` non viene mai chiamata
3. Oppure il valore viene scritto in memoria ma fprintf() non lo stampa

## Codice Attuale (Modifiche Fatte)

### keyboard.c - Cambiamenti
```c
/* Line ~5-6: Aggiunto contatore timeout calls */
int timeout_call_count = 0;
int last_timeout_release = -1;

/* Line ~30: Timeout aggressivo a 1 frame */
#define KEY_REPEAT_TIMEOUT 1

/* Line ~40-42: Filtro PS/2 control bytes */
if (scancode == 0xE0 || scancode == 0xFA || scancode == 0xFE || scancode == 0xAA) {
    continue;
}

/* Line ~45: Extract scancode correttamente */
unsigned char actual_scancode = scancode & 0x7F;

/* Line ~117: Incrementa timeout_call_count */
void update_keyboard_timeouts(void) {
    timeout_call_count++;
    ...
}

/* Line ~149: Printf timeout_call_count nel KEYLOG.TXT */
fprintf(fp, "Total INT9 events: %u, Timeout calls: %d\n\n", debug_log_index, timeout_call_count);
```

### keyboard.h - Cambiamenti
```c
extern int last_timeout_release;
extern int timeout_call_count;
```

### main.c - Cambiamenti
```c
/* Line ~157: Chiama update_keyboard_timeouts() dopo STI */
update_keyboard_timeouts();

/* Line ~160-164: Debug visuale per timeout (quadratino rosso) */
if (last_timeout_release >= 0) {
    draw_filled_rect(280, 10, 10, 10, 4);  /* Red box */
    last_timeout_release = -1;
}
```

### video.c - Bugfix
```c
/* Line 126: Cambiato regs.x.bx in regs.w.bx (Watcom 16-bit) */
regs.w.bx = index;
```

## Cosa Funziona
✅ Compilazione con `wcl` (16-bit compiler per DOS)
✅ Interrupt handler INT9 legge scancodes correttamente
✅ 0x2A e 0x48 vengono ricevuti dal controller PS/2
✅ RELEASE events arrivano (quando arrivano)
✅ Game loop gira (frame counter incrementa)
✅ 4 quadrati indicatori UP/DOWN/LEFT/RIGHT disegnano correttamente

## Cosa Non Funziona
❌ Timeout non rilascia il tasto dopo KEY_REPEAT_TIMEOUT frame
❌ timeout_call_count non appare nel KEYLOG.TXT
❌ Quadratino rosso (last_timeout_release) non appare mai
❌ Tasto rimane bloccato per ~20 secondi, poi si sblocca misteriosamente

## Errori da Evitare in Futuro
1. ❌ **Non usare `wcl386` per DOS real-mode** - Usare `wcl` (16-bit)
2. ❌ **Non dichiarare variabili nel mezzo del blocco while** - C89 richiede dichiarazioni all'inizio della funzione
3. ❌ **Non ignorare il filtro 0xE0 per extended keys** - PS/2 usa prefix bytes che vanno filtrati
4. ❌ **Non filtrare duplicate PRESS events** - Il BIOS ha bisogno di vederli per generare corretti RELEASE
5. ❌ **Non inviare EOI manualmente** - Lasciare che BIOS lo faccia tramite _chain_intr()
6. ❌ **Non usare printf() nel game loop** - Blocca gli interrupt e causa freeze
7. ❌ **Non assumere che variabili globali siano linkate correttamente** - Verificare con test diagnostico
8. ❌ **Non mappare più tasti allo stesso codice** - Ogni tasto ha un codice unico
9. ⚠️ **WATCOM STRUCT UNION**: Per 16-bit real mode:
   - Usare `regs.h.ah`, `regs.h.al` per registri 8-bit
   - Usare `regs.w.bx` per registri 16-bit (NON `regs.x.bx`)
   - NOT `regs.x.bx` - quel field non esiste in 16-bit mode

## Test Diagnostici da Fare Domani

### Priority 1: Verificare se timeout_call_count viene incrementato
```
1. Compilare
2. Premi UP brevemente (1-2 volte)
3. Premi ESC
4. Leggi KEYLOG.TXT, riga 2
5. Se "Timeout calls: 0" → la funzione non viene chiamata
6. Se "Timeout calls: 5000+" → la funzione è chiamata ma il timeout non funziona
```

### Priority 2: Se timeout_call_count = 0
- Verificare che `update_keyboard_timeouts()` sia effettivamente in main.c line 157
- Aggiungere printf() PRIMA di set_mode_13h() per verificare che il link sia OK
- Considerare di muovere `timeout_call_count++` in un punto diverso

### Priority 3: Se timeout_call_count > 0 ma no red box
- Il timeout sta incrementando ma non raggiunge KEY_REPEAT_TIMEOUT
- Potrebbe essere che key_state venga azzerato da qualcos'altro prima

### Priority 4: Se tutto funziona ma tasto bloccato comunque
- Significa che qualcos'altro OLTRE al timeout sta rilasciando il tasto dopo 20 sec
- Potrebbe essere una feature dell'emulatore 86Box stessa

## Compilazione Corretta
```bash
# Dalla directory /home/giovanni/dosgames/platform
bash -i -c "wcl -I/home/giovanni/watcom/h -ml -5 -os -s src/keyboard.c src/main.c src/video.c 2>&1 && mv keyboard.exe GAME.EXE"
```

## File Chiavi
- `/home/giovanni/dosgames/platform/src/keyboard.c` - INT9 handler
- `/home/giovanni/dosgames/platform/src/main.c` - Game loop con timeout call
- `/home/giovanni/dosgames/platform/src/keyboard.h` - Dichiarazioni pubbliche
- `/home/giovanni/dosgames/platform/GAME.EXE` - Eseguibile compilato

## Next Steps
1. ✅ Domani: Leggere "Timeout calls: XXX" dal KEYLOG.TXT
2. Se 0: Debuggare perché update_keyboard_timeouts() non è chiamata
3. Se > 0: Debuggare perché il timeout non rilascia il tasto
4. Considerare approccio alternativo: polling diretto dello stato tastiera via INT 0x16 invece di interrupt-driven
