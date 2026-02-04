#!/bin/bash

set -e

# ==============================================================================
# mkfloppy.sh - Crea una o più immagini floppy da 1.44MB e ci copia dentro file.
#
# USO:
#   sudo ./mkfloppy.sh -o <nome_immagine.img> <file1> <directory1> ...
#
# NOTE:
#   Se il contenuto supera 1.44MB, crea automaticamente più immagini
#   (output_1.img, output_2.img, ecc.) utilizzando una distribuzione greedy.
#
# ESEMPIO:
#   sudo ./mkfloppy.sh -o mioprogetto.img main.exe dati.txt
# ==============================================================================

set -e # Esce immediatamente se un comando fallisce

# --- Costanti ---
BLOCK_SIZE=512

# --- Variabili globali ---
MOUNT_POINTS=()
FLOPPY_SIZE_BYTES=1474560  # Default: 1.44MB
BLOCK_COUNT=2880           # Default: 1.44MB
USE_COMPRESSION=false
COMPRESS_FILE=""
PKUNZIP_PATH=""

# --- Funzione di aiuto ---
usage() {
  echo "Uso: $0 [-s <dimensione>] [-z] -o <nome_immagine.img> <file1> [<file2> ...]"
  echo "  -s: (Opzionale) Dimensione floppy: 1.44 o 2.88 (default: 1.44)"
  echo "  -z: (Opzionale) Comprime i file con ZIP prima di copiare nei floppy"
  echo "  -o: (Obbligatorio) Specifica il nome del file immagine di output."
  echo "  <file...>: (Obbligatorio) Uno o più file o directory da copiare nel floppy."
  echo ""
  echo "Esempi:"
  echo "  $0 -o backup.img file1 file2"
  echo "  $0 -z -o backup.img /path/to/directory/"
  exit 1
}

# --- Funzione per impostare le dimensioni del floppy ---
set_floppy_size() {
  local size="$1"
  case "$size" in
    1.44|144)
      FLOPPY_SIZE_BYTES=1474560  # 1.44MB = 1440 * 1024
      BLOCK_COUNT=2880
      ;;
    2.88|288)
      FLOPPY_SIZE_BYTES=2949120  # 2.88MB = 2880 * 1024
      BLOCK_COUNT=5760
      ;;
    *)
      echo "Errore: dimensione floppy non supportata: $size"
      echo "Usare 1.44 o 2.88"
      exit 1
      ;;
  esac
}

# --- Funzione per ottenere la dimensione di un file/directory ---
get_size() {
  local item="$1"
  du -sb "$item" 2>/dev/null | awk '{print $1}'
}

# --- Funzione per espandere directory in lista di file ---
expand_to_files() {
  local item="$1"
  if [ -f "$item" ]; then
    echo "$item"
  elif [ -d "$item" ]; then
    find "$item" -type f
  fi
}

# --- Funzione per creare il file batch di copia ---
create_batch_file() {
  local num_images=$1
  local batch_file="/tmp/RESTORE.BAT"

  cat > "$batch_file" << 'BATCH_EOF'
@echo off
cls
echo ====================================
echo Copia dei file dai floppy
echo ====================================
echo.
echo Destinazione: C:\FLOPPY
echo.

rem Crea la directory di destinazione se non esiste
if not exist C:\FLOPPY mkdir C:\FLOPPY

BATCH_EOF

  # Genera le sezioni per ogni floppy
  local i
  for ((i=1; i<=num_images; i++)); do
    cat >> "$batch_file" << EOF

:FLOPPY$i
cls
echo ====================================
echo Floppy $i di $num_images
echo ====================================
echo.
echo Copia dei file in corso da A:\ a C:\FLOPPY\
echo.
copy A:\*.* C:\FLOPPY\ /Y

EOF
    if [ $i -lt $num_images ]; then
      cat >> "$batch_file" << EOF
echo.
echo Floppy $i completato!
echo.
echo *** Inserire il FLOPPY $((i+1)) nel drive A: ***
echo.
pause
goto FLOPPY$((i+1))

EOF
    fi
  done

  cat >> "$batch_file" << 'BATCH_EOF'

echo.
echo ====================================
echo Copia completata!
echo ====================================
echo.
echo I file sono stati copiati in C:\FLOPPY
echo.
pause
BATCH_EOF

  echo "$batch_file"
}

# --- Funzione per creare il file batch di estrazione da ZIP ---
create_extract_batch_file() {
  local num_images=$1
  local zip_filename=$2
  local batch_file="/tmp/EXTRACT.BAT"
  local i

  # Crea il batch file riga per riga
  {
    echo '@echo off'
    echo 'cls'
    echo 'echo ===================================='
    echo 'echo Estrazione dei file da ZIP'
    echo 'echo ===================================='
    echo 'echo.'
    echo 'echo Destinazione: C:\'
    echo 'echo.'
    echo 'rem Crea la directory temporanea'
    echo 'if not exist C:\TEMP mkdir C:\TEMP'
    echo ''

    # Genera le sezioni per ogni floppy
    for ((i=1; i<=num_images; i++)); do
      echo ''
      echo ":FLOPPY$i"
      echo 'cls'
      echo 'echo ===================================='
      printf 'echo Floppy %d di %d\n' $i $num_images
      echo 'echo ===================================='
      echo 'echo.'
      echo 'echo Copia file da A: a C:\TEMP'
      echo 'echo.'
      echo 'copy A:\*.* C:\TEMP /Y'
      echo ''

      if [ $i -lt $num_images ]; then
        echo 'echo.'
        printf 'echo Floppy %d copiato!\n' $i
        echo 'echo.'
        printf 'echo *** Inserire FLOPPY %d in A: ***\n' $((i+1))
        echo 'echo.'
        echo 'pause'
        printf 'goto FLOPPY%d\n' $((i+1))
      fi
    done

    # Sezione finale
    echo ''
    echo 'echo.'
    echo 'echo ===================================='
    echo 'echo Tutti i floppy copiati!'
    echo 'echo ===================================='
    echo 'echo.'
    echo 'echo Estrazione file ZIP...'
    echo 'echo.'
    printf 'pkunzip -e C:\TEMP\%s C:\n' "$zip_filename"
    echo ''
    echo 'echo.'
    echo 'echo ===================================='
    echo 'echo Estrazione completata!'
    echo 'echo ===================================='
    echo 'echo.'
    echo 'echo I file sono in C:\'
    echo 'echo.'
    echo 'pause'
  } > "$batch_file"

  echo "$batch_file"
}

# --- Funzione per creare una singola immagine floppy ---
create_floppy_image() {
  local image_name="$1"
  shift
  local files=("$@")
  local mount_point
  local mount_error
  local f

  mount_point=$(mktemp -d)
  if [ ! -d "$mount_point" ]; then
    echo "Errore: impossibile creare directory temporanea."
    return 1
  fi
  MOUNT_POINTS+=("$mount_point")

  echo "  Creazione dell'immagine '$image_name'..."
  if ! dd if=/dev/zero of="$image_name" bs=$BLOCK_SIZE count=$BLOCK_COUNT &>/dev/null; then
    echo "Errore: impossibile creare l'immagine."
    rmdir "$mount_point" &>/dev/null
    return 1
  fi

  echo "  Formattazione in FAT12..."
  if ! mkfs.fat -F 12 -n "DATADISK" "$image_name" &>/dev/null; then
    echo "Errore: impossibile formattare l'immagine."
    rm -f "$image_name"
    rmdir "$mount_point" &>/dev/null
    return 1
  fi

  echo "  Montaggio..."
  mount_error=$(mount -o loop "$image_name" "$mount_point" 2>&1)
  if [ $? -ne 0 ]; then
    echo "Errore: impossibile montare l'immagine."
    echo "  Dettagli: $mount_error"
    rm -f "$image_name"
    rmdir "$mount_point" &>/dev/null
    return 1
  fi

  echo "  Copia dei file..."
  if ! cp -r "${files[@]}" "$mount_point/" 2>&1; then
    echo "Errore: impossibile copiare i file."
    umount "$mount_point" &>/dev/null || true
    rm -f "$image_name"
    rmdir "$mount_point" &>/dev/null
    return 1
  fi

  # Converti i file batch a CRLF (compatibile MS-DOS)
  for f in "$mount_point"/*.BAT; do
    if [ -f "$f" ]; then
      # Prova unix2dos se disponibile
      if command -v unix2dos &>/dev/null; then
        unix2dos "$f" &>/dev/null || true
      else
        # Altrimenti usa sed per convertire LF a CRLF
        sed -i 's/$/\r/' "$f" || true
      fi
    fi
  done

  echo "  File copiati:"
  ls -lh "$mount_point" | tail -n +2

  echo "  Smontaggio..."
  if ! umount "$mount_point" 2>&1; then
    echo "Errore: impossibile smontare l'immagine."
    return 1
  fi

  if ! rmdir "$mount_point" 2>&1; then
    echo "Errore: impossibile rimuovere la directory temporanea."
    return 1
  fi
}

# --- Parsing degli argomenti ---
OUTPUT_IMAGE=""
FLOPPY_SIZE="1.44"

while getopts "s:zo:" opt; do
  case $opt in
    s) FLOPPY_SIZE="$OPTARG" ;;
    z) USE_COMPRESSION=true ;;
    o) OUTPUT_IMAGE="$OPTARG" ;;
    \?) usage ;;
  esac
done
shift $((OPTIND -1))

# --- Validazione input ---
if [ -z "$OUTPUT_IMAGE" ] || [ "$#" -eq 0 ]; then
  echo "Errore: mancano argomenti obbligatori."
  usage
fi

# Imposta le dimensioni del floppy
set_floppy_size "$FLOPPY_SIZE"

# Cerca PKUNZIP.EXE nella directory dello script
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$SCRIPT_DIR/PKUNZIP.EXE" ]; then
  PKUNZIP_PATH="$SCRIPT_DIR/PKUNZIP.EXE"
elif [ -f "PKUNZIP.EXE" ]; then
  PKUNZIP_PATH="./PKUNZIP.EXE"
fi

# --- Gestione compressione ---
if [ "$USE_COMPRESSION" = true ]; then
  # Verifica che zip sia disponibile
  if ! command -v zip &> /dev/null; then
    echo "Errore: il comando 'zip' non è disponibile."
    echo "Installa zip per usare l'opzione -z"
    exit 1
  fi

  # Crea il file ZIP
  base_zip_name="${OUTPUT_IMAGE%.*}"
  COMPRESS_FILE="${base_zip_name}.zip"

  echo "Compressione dei file in $COMPRESS_FILE..."

  # Ottieni il path assoluto del file ZIP per usarlo nei subshell
  abs_compress_file="$(cd "$(dirname "$COMPRESS_FILE")" 2>/dev/null && pwd)" || abs_compress_file="$(pwd)"
  abs_compress_file="$abs_compress_file/$(basename "$COMPRESS_FILE")"

  # Per ogni item, zippa dalla directory parent per evitare percorsi assoluti
  for item in "$@"; do
    # Ottieni il path assoluto dell'item
    abs_item="$(cd "$(dirname "$item")" && pwd)/$(basename "$item")"
    parent_dir="$(dirname "$abs_item")"
    base_name="$(basename "$abs_item")"

    # Zippa dalla directory parent per mantenere la struttura relativa corretta
    echo "  Aggiunta: $base_name"
    (cd "$parent_dir" && zip -r -q "$abs_compress_file" "$base_name" 2>&1)
  done

  if [ ! -f "$COMPRESS_FILE" ]; then
    echo "Errore: impossibile creare il file ZIP."
    cleanup 1
  fi

  echo "Compressione completata. Dimensione: $(du -h "$COMPRESS_FILE" | cut -f1)"
  echo ""

  # Imposta i file da usare come il file ZIP compresso
  set -- "$COMPRESS_FILE"
fi

# --- Cleanup function ---
cleanup() {
  local mp
  echo "Esecuzione pulizia..."
  for mp in "${MOUNT_POINTS[@]}"; do
    umount "$mp" &>/dev/null || true
    rmdir "$mp" &>/dev/null || true
  done
  exit "${1:-0}"
}
trap 'cleanup 1' EXIT INT TERM

if [ "$EUID" -ne 0 ]; then
  echo "Errore: questo script necessita di privilegi di root per montare l'immagine."
  echo "Per favore, eseguilo con 'sudo'."
  exit 1
fi

for cmd in dd mkfs.fat du; do
  if ! command -v $cmd &> /dev/null; then
    echo "Errore: il comando richiesto '$cmd' non è stato trovato."
    exit 1
  fi
done

# --- Calcolo delle dimensioni e creazione dei batch ---
echo "Analisi dei file..."

declare -a files_array
declare -a sizes_array
local_total_size=0

for item in "$@"; do
  if [ ! -e "$item" ]; then
    echo "Errore: '$item' non esiste."
    cleanup 1
  fi

  # Espandi directory in file individuali
  while IFS= read -r file; do
    size=$(get_size "$file")
    files_array+=("$file")
    sizes_array+=("$size")
    ((local_total_size += size))
  done < <(expand_to_files "$item")
done

# Estrai basename e estensione dal nome dell'immagine per generare i nomi numerati
base_name="${OUTPUT_IMAGE%.*}"
extension="${OUTPUT_IMAGE##*.}"
if [ "$extension" = "$OUTPUT_IMAGE" ]; then
  extension=""
  base_name="$OUTPUT_IMAGE"
else
  extension=".$extension"
fi

# Distribuzione greedy dei file in batch
echo ""
echo "Distribuzione dei file in batch greedy (Floppy $FLOPPY_SIZE MB)..."

if [ ${#files_array[@]} -eq 0 ]; then
  echo "Errore: nessun file da processare!"
  cleanup 1
fi

declare -a batches
declare -a batch_current
batch_size=0
image_count=0

for i in "${!files_array[@]}"; do
  file="${files_array[$i]}"
  size="${sizes_array[$i]}"

  if (( size > FLOPPY_SIZE_BYTES )); then
    echo "Errore: il file '$file' ($size byte) supera la capacità del floppy ($FLOPPY_SIZE_BYTES byte)."
    echo "Comprimere o suddividere manualmente il file."
    cleanup 1
  fi

  if (( batch_size + size <= FLOPPY_SIZE_BYTES )); then
    batch_current+=("$file")
    batch_size=$((batch_size + size))
  else
    if (( ${#batch_current[@]} > 0 )); then
      image_count=$((image_count + 1))
      batches+=("$image_count:$(printf '%s|' "${batch_current[@]}")")
    fi
    batch_current=("$file")
    batch_size=$size
  fi
done

if (( ${#batch_current[@]} > 0 )); then
  image_count=$((image_count + 1))
  batch_str=$(printf '%s|' "${batch_current[@]}")
  batches+=("$image_count:$batch_str")
fi

if [ $image_count -eq 0 ]; then
  echo "Errore: nessun batch creato!"
  cleanup 1
fi

# --- Creazione delle immagini floppy ---
echo ""
echo "Creazione di $image_count immagine(i) floppy..."
echo ""

# Crea il file batch (sarà aggiunto al primo floppy)
if [ "$USE_COMPRESSION" = true ]; then
  zip_filename=$(basename "$COMPRESS_FILE")
  BATCH_FILE=$(create_extract_batch_file "$image_count" "$zip_filename")
  BATCH_NAME="EXTRACT.BAT"
else
  BATCH_FILE=$(create_batch_file "$image_count")
  BATCH_NAME="RESTORE.BAT"
fi

for batch_entry in "${batches[@]}"; do
  batch_num="${batch_entry%%:*}"
  batch_files_str="${batch_entry#*:}"

  # Converti la stringa delimitata da | in array
  IFS='|' read -ra batch_files <<< "$batch_files_str"

  # Rimuovi l'ultimo elemento solo se è vuoto (causato dalla | finale)
  if [ ${#batch_files[@]} -gt 0 ] && [ -z "${batch_files[-1]}" ]; then
    unset 'batch_files[-1]'
  fi

  image_name="${base_name}_${batch_num}${extension}"

  echo "Immagine $batch_num/$image_count: $image_name"
  echo "  File da copiare:"
  for f in "${batch_files[@]}"; do
    size=$(get_size "$f")
    printf "    - %s (%s byte)\n" "$f" "$size"
  done

  # Se è il primo floppy, aggiungi il batch file
  if [ $batch_num -eq 1 ]; then
    echo "  + Script automatico ($BATCH_NAME)"
  fi

  # Se è il primo floppy e abbiamo PKUNZIP.EXE e compressione, includerlo
  if [ $batch_num -eq 1 ] && [ "$USE_COMPRESSION" = true ] && [ -n "$PKUNZIP_PATH" ]; then
    echo "  + Utilità di estrazione (PKUNZIP.EXE)"
  fi
  echo ""

  # Crea l'immagine
  if [ $batch_num -eq 1 ]; then
    # Primo floppy: includi il batch file
    if [ "$USE_COMPRESSION" = true ] && [ -n "$PKUNZIP_PATH" ]; then
      # Con compressione e PKUNZIP disponibile
      create_floppy_image "$image_name" "$BATCH_FILE" "$PKUNZIP_PATH" "${batch_files[@]}" || cleanup 1
    else
      # Con compressione ma senza PKUNZIP
      create_floppy_image "$image_name" "$BATCH_FILE" "${batch_files[@]}" || cleanup 1
    fi
  else
    # Floppy successivi: solo file
    create_floppy_image "$image_name" "${batch_files[@]}" || cleanup 1
  fi
  echo ""
done

# Pulisci i file temporanei
rm -f "$BATCH_FILE"
# Nota: il file ZIP non viene eliminato perché potrebbe servire all'utente
# Se vuoi eliminarlo automaticamente, decommentare la riga seguente:
# rm -f "$COMPRESS_FILE"

echo "Operazione completata con successo!"
echo ""

if [ "$USE_COMPRESSION" = true ]; then
  echo "File compresso: $COMPRESS_FILE"
  echo ""
fi

if [ $image_count -gt 1 ]; then
  echo "Sono state create $image_count immagini:"
  for ((i=1; i<=image_count; i++)); do
    echo "  - ${base_name}_${i}${extension}"
  done
else
  echo "L'immagine '${base_name}_1${extension}' è pronta per essere usata."
fi

if [ "$USE_COMPRESSION" = true ]; then
  echo ""
  echo "In MS-DOS:"
  echo "  1. Avvia il primo floppy"
  echo "  2. Esegui: $BATCH_NAME"
  if [ -z "$PKUNZIP_PATH" ]; then
    echo "  3. Avrai bisogno di PKUNZIP.EXE nel primo floppy"
    echo "     Posiziona il file PKUNZIP.EXE nella directory dello script e riscrivi i floppy"
  fi
fi

