# E60 Showroom

3D showroom over the knowledge base. Orbit the car, click a system marker, read the
authored explanation and its sources.

## Run

Two processes: the showroom, and the answer service behind it.

```bash
cd app && npm install
npm run api &      # retrieval + generation on 127.0.0.1:8788
npm run dev        # http://localhost:5173, /api proxied to 8788
```

## Swap in the real car

The GLB is `public/models/e60.glb` (2009 BMW M5 E60, 8.5 MB, 179 meshes). Replace it, keep the name. The loader measures
whatever it is given, scales it to 4.93 m long, sits it on the floor, and maps markers
onto the measured bounding box, so nothing else needs editing.

Current file is the real E60. Earlier placeholders were moved to `models-unused/` (not served).
Other E60 options and their licences:

| Model | id | faces |
|---|---|---|
| 2008 BMW 5-Series Sedan (E60) | 0322c8a670b243bb8e008c13eae5747c | 1,148 |
| BMW 5 Series E60 2004-2010 | 9130e36705c24f98a764b7886d1385f6 | 934k |
| BMW 5 Series E60 2004-2010 | 1473389ddc0c4da685432debe52e2dfc | 1.18M |

Sketchfab download needs an account (API returns 401 without OAuth). CC BY requires
crediting the author. Compress before shipping:

```bash
npx @gltf-transform/cli optimize in.glb public/models/bmw2018.glb --texture-compress webp
```

## Structure

- `src/Showroom.tsx` canvas, lights, reflective floor, loader, markers, camera rig
- `src/App.tsx` top bar, system rail, detail panel, part drill-down
- `src/data/kb.json` 12 systems, 11 part panels, sources. Rebuild with `python3 ../pipeline/28_export_kb.py`
- `src/styles.css` tokens and layout

## Markers

Stored as fractions of the car: `[fx, fy, fz]`, fx across the width, fy up from the
ground, fz along the length (0 rear, 1 front). Fractions survive a model swap.

## RAG

`server/rag.py` answers questions from the 8,100-chunk library.

1. **Retrieve** — BM25 over chunk text plus weighted title and component metadata, top 6.
2. **Generate** — the passages go into a prompt that forbids outside knowledge and demands `[n]` citations. With no credential it falls back to extractive answering, so the endpoint never fails.
3. **Cite** — every passage returns title, heading, publisher, licence and URL, which the chat renders as chips.

`GET /api/health` reports chunk count and whether a credential was found.
`POST /api/ask {question, k, system}` returns `answer`, `mode`, `passages`.

Credential order: `NOUS_API_KEY` / `OPENAI_API_KEY` from the environment, then the local
Hermes credential in `~/.hermes/auth.json` as a development convenience. That token lasts
about an hour and refreshes inside Hermes, so it will expire for a deployed service.
Set `NOUS_API_KEY` before shipping.

## Known gaps

- Markers are annotation pins with depth testing off, so all twelve stay visible from any angle. They are placed by fraction of the bounding box, not by mesh.
- Pins for engine, ignition, electrical and cooling cluster on the bonnet because those systems all live at the front.
- 11 of 64 parts have written panels; the rest show the system overview.
- Retrieval is lexical. "VANOS" finds mentions but no mechanism text, because the corpus
  never explains it; an embedding model would not fix that, more authored content would.
- Not deployed.
