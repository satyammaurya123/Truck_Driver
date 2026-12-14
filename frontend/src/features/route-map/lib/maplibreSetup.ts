/**
 * Prepares MapLibre for Vite. Imported once, before the first map is created.
 *
 * MapLibre loads its web worker from a file next to its own module. Vite moves that
 * module while pre-bundling, so the worker gets a URL that Vite serves and builds
 * instead. This is the Vite setup from OpenFreeMap's quick start.
 */
import 'maplibre-gl/dist/maplibre-gl.css';
import { setWorkerUrl } from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';

setWorkerUrl(workerUrl);
