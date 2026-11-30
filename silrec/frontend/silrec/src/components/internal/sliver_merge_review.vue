<template>
    <div class="sliver-review" :class="windowMode">
        <div class="sliver-review-header">
            <div class="sliver-review-header-title">
                <h4 class="mb-1">
                    <i class="bi bi-scissors me-2"></i>Sliver Merge Review
                </h4>
                <p class="text-muted mb-0 small">
                    <span v-if="prompted.length">
                        {{ prompted.length }} sliver{{
                            prompted.length === 1 ? '' : 's'
                        }}
                        require a decision
                        <span class="text-muted"
                            >(objective <code>auto_merge=False</code> cut from
                            historical polygons)</span
                        >.
                    </span>
                    <span v-if="autoMergeable.length">
                        {{ autoMergeable.length }} sliver{{
                            autoMergeable.length === 1 ? '' : 's'
                        }}
                        will be auto-merged.
                    </span>
                    <span v-if="rememberedSkipped">
                        {{ rememberedSkipped }} previously marked "do not
                        merge".
                    </span>
                </p>
            </div>
            <div class="window-controls">
                <button
                    class="window-btn"
                    :title="windowMode === 'minimized' ? 'Restore' : 'Minimise'"
                    @click="toggleMinimise"
                >
                    <i
                        class="bi"
                        :class="
                            windowMode === 'minimized'
                                ? 'bi-window'
                                : 'bi-dash-lg'
                        "
                    ></i>
                </button>
                <button
                    class="window-btn"
                    :title="
                        windowMode === 'maximized' ? 'Restore size' : 'Maximise'
                    "
                    @click="toggleMaximise"
                >
                    <i
                        class="bi"
                        :class="
                            windowMode === 'maximized'
                                ? 'bi-fullscreen-exit'
                                : 'bi-arrows-fullscreen'
                        "
                    ></i>
                </button>
                <button
                    class="window-btn window-btn-close"
                    title="Close"
                    @click="requestClose"
                >
                    <i class="bi bi-x-lg"></i>
                </button>
            </div>
        </div>

        <div v-show="windowMode !== 'minimized'" class="sliver-review-body">
            <!-- Sliver list -->
            <div class="sliver-list-panel">
                <div class="sliver-list-title">
                    Slivers
                    <span class="legend">
                        <span class="legend-item legend-prompt"></span> requires
                        decision
                        <span class="legend-item legend-auto"></span> auto-merge
                    </span>
                </div>
                <div class="sliver-list">
                    <button
                        v-for="(c, i) in allSlivers"
                        :key="c.sliver.key"
                        class="sliver-item"
                        :class="{
                            active: i === selectedIndex,
                            'sliver-prompt': c.type === 'prompt',
                            'sliver-auto': c.type === 'auto',
                        }"
                        @click="selectSliver(i)"
                    >
                        <span class="sliver-item-label">
                            <span
                                class="sliver-item-type"
                                :title="
                                    c.type === 'prompt'
                                        ? 'Requires decision'
                                        : 'Will be auto-merged'
                                "
                            >
                                <i
                                    class="bi"
                                    :class="
                                        c.type === 'prompt'
                                            ? 'bi-exclamation-triangle'
                                            : 'bi-check-circle'
                                    "
                                ></i>
                            </span>
                            #{{ i + 1 }} — {{ c.obj_code }}
                            <span class="text-muted small">
                                {{ c.sliver.area_ha }} ha
                            </span>
                        </span>
                        <span
                            v-if="c.type === 'prompt'"
                            class="sliver-item-status"
                            :class="statusClass(c)"
                        >
                            <i class="bi" :class="statusIcon(c)"></i>
                        </span>
                    </button>
                </div>
            </div>

            <!-- Map + decision -->
            <div class="sliver-map-panel">
                <div class="maps-row" :class="{ 'has-post': showPostMap }">
                    <div class="map-wrapper">
                        <div v-if="showPostMap" class="map-label">
                            Pre-merge
                        </div>
                        <div ref="mapEl" class="sliver-map"></div>
                        <div class="map-controls">
                            <button
                                class="map-ctrl-btn"
                                title="Zoom in"
                                @click="zoomBy(1)"
                            >
                                <i class="bi bi-plus-lg"></i>
                            </button>
                            <button
                                class="map-ctrl-btn"
                                title="Zoom out"
                                @click="zoomBy(-1)"
                            >
                                <i class="bi bi-dash-lg"></i>
                            </button>
                            <button
                                class="map-ctrl-btn"
                                title="Zoom to Geometry"
                                @click="zoomToGeometry"
                            >
                                <i class="bi bi-bounding-box-circles"></i>
                            </button>
                            <button
                                class="map-ctrl-btn"
                                title="Zoom to Sliver"
                                @click="zoomToSliver"
                            >
                                <i class="bi bi-crosshair"></i>
                            </button>
                            <button
                                class="map-ctrl-btn"
                                :class="{ active: showContext }"
                                title="Toggle cut-polygon outlines"
                                @click="toggleContext"
                            >
                                <i class="bi bi-bounding-box"></i>
                            </button>
                        </div>
                    </div>

                    <div v-if="showPostMap" class="map-wrapper">
                        <div class="map-label">Post-merge</div>
                        <div ref="postMapEl" class="sliver-map"></div>
                    </div>
                </div>

                <div v-if="current" class="decision-panel">
                    <div class="decision-prompt">
                        Sliver <strong>#{{ selectedIndex + 1 }}</strong> ({{
                            current.obj_code
                        }}
                        — {{ current.sliver.area_ha }} ha).
                        <template v-if="readOnly">
                            <span class="badge bg-secondary ms-1"
                                >Read-only</span
                            >
                        </template>
                        <template v-else-if="current.type === 'prompt'">
                            Merge into which neighbour?
                        </template>
                        <template v-else>
                            <span class="badge bg-success ms-1"
                                >Auto-merge</span
                            >
                            will merge into its longest-boundary neighbour
                            (Neighbour #1) — no decision needed.
                        </template>
                    </div>

                    <!-- Read-only decision summary -->
                    <div v-if="readOnly" class="decision-readonly">
                        <i
                            class="bi me-1"
                            :class="
                                decisions[current.sliver.key] &&
                                decisions[current.sliver.key] !== 'skip'
                                    ? 'bi-check-circle text-success'
                                    : 'bi-x-circle text-danger'
                            "
                        ></i>
                        <strong>{{ decisionText(current) }}</strong>
                    </div>

                    <!-- Editable neighbour options -->
                    <template v-else-if="current.type === 'prompt'">
                        <div
                            v-for="(n, ni) in current.neighbours"
                            :key="n.key"
                            class="decision-option"
                            :class="{
                                selected:
                                    decisions[current.sliver.key] === n.key,
                            }"
                            @click="decisionForCurrent = n.key"
                        >
                            <input
                                type="radio"
                                :name="'sliver-' + selectedIndex"
                                :value="n.key"
                                v-model="decisionForCurrent"
                            />
                            <span class="decision-label">
                                <span
                                    class="neighbour-swatch"
                                    :style="{ background: neighbourColor(ni) }"
                                ></span>
                                Neighbour #{{ ni + 1 }}
                                <span class="text-muted small">
                                    — shared boundary
                                    {{ n.shared_length.toFixed(1) }} m,
                                    {{ n.area_ha }} ha
                                </span>
                                <span
                                    v-if="ni === 0"
                                    class="badge bg-secondary ms-1"
                                    title="Default auto-merge choice"
                                    >longest boundary</span
                                >
                            </span>
                        </div>

                        <div
                            class="decision-option decision-skip"
                            :class="{
                                selected:
                                    decisions[current.sliver.key] === 'skip',
                            }"
                            @click="decisionForCurrent = 'skip'"
                        >
                            <input
                                type="radio"
                                :name="'sliver-' + selectedIndex"
                                value="skip"
                                v-model="decisionForCurrent"
                            />
                            <span class="decision-label">
                                <i class="bi bi-x-circle text-danger"></i>
                                Do not merge this sliver
                            </span>
                        </div>
                    </template>
                </div>
            </div>
        </div>

        <div v-show="windowMode !== 'minimized'" class="sliver-review-footer">
            <span class="text-muted small me-auto">
                <i class="bi bi-arrow-left me-1"></i>
                <i class="bi bi-arrow-right"></i> navigate slivers
            </span>
            <button
                class="btn btn-secondary"
                @click="prev"
                :disabled="selectedIndex === 0"
            >
                <i class="bi bi-chevron-left"></i> Previous
            </button>
            <button
                class="btn btn-primary"
                @click="next"
                :disabled="selectedIndex >= allSlivers.length - 1"
            >
                Next <i class="bi bi-chevron-right"></i>
            </button>
            <button class="btn btn-success" @click="submit" v-if="!readOnly">
                <i class="bi bi-check-lg"></i> Continue Processing
            </button>
            <button class="btn btn-secondary" @click="requestClose" v-else>
                <i class="bi bi-x-lg"></i> Close
            </button>
        </div>
    </div>
</template>

<script>
import 'ol/ol.css';
import Map from 'ol/Map';
import View from 'ol/View';
import VectorLayer from 'ol/layer/Vector';
import VectorSource from 'ol/source/Vector';
import GeoJSON from 'ol/format/GeoJSON';
import Feature from 'ol/Feature';
import { Style, Fill, Stroke, Text } from 'ol/style';
import Swal from 'sweetalert2';

const NEIGHBOUR_COLORS = [
    '#2c7fb8',
    '#41b6c4',
    '#7fcdbb',
    '#a1dab4',
    '#fed98e',
    '#fe9929',
    '#d95f0e',
    '#c51b7d',
];

export default {
    name: 'SliverMergeReview',
    props: {
        prompted: { type: Array, required: true },
        autoMergeable: { type: Array, default: () => [] },
        autoMergeCount: { type: Number, default: 0 },
        rememberedSkipped: { type: Number, default: 0 },
        contexts: { type: Object, default: () => ({}) },
        readOnly: { type: Boolean, default: false },
        processedIters: { type: Object, default: () => ({}) },
    },
    emits: ['complete', 'cancel', 'save'],
    data() {
        return {
            selectedIndex: 0,
            decisions: {},
            map: null,
            vectorSource: null,
            contextSource: null,
            contextLayer: null,
            sliverFeature: null,
            showContext: true,
            dirty: false,
            hasChanges: false,
            postMap: null,
            postSource: null,
            windowMode: 'normal', // 'normal' | 'maximized' | 'minimized'
        };
    },
    computed: {
        // Prompted (light-yellow) first, then auto-mergeable (light-green).
        allSlivers() {
            const prompted = this.prompted.map((c) => ({
                ...c,
                type: 'prompt',
            }));
            const auto = this.autoMergeable.map((c) => ({
                ...c,
                type: 'auto',
            }));
            return [...prompted, ...auto];
        },
        current() {
            return this.allSlivers[this.selectedIndex] || null;
        },
        // v-model target for the current sliver's decision radios.
        decisionForCurrent: {
            get() {
                return this.current
                    ? this.decisions[this.current.sliver.key]
                    : null;
            },
            set(val) {
                if (!this.current) return;
                if (this.decisions[this.current.sliver.key] !== val) {
                    this.decisions = {
                        ...this.decisions,
                        [this.current.sliver.key]: val,
                    };
                    this.dirty = true;
                    this.hasChanges = true;
                }
            },
        },
        // Show a second (post-merge) map when post-merge geometry is supplied.
        showPostMap() {
            return Object.keys(this.processedIters).length > 0;
        },
    },
    watch: {
        prompted: {
            immediate: true,
            handler() {
                // Default every prompted sliver to "Do not merge" (the first
                // time), then restore the previously-saved decision if one exists.
                const defaults = {};
                for (const c of this.prompted) {
                    const saved = c.saved_decision;
                    if (
                        saved &&
                        saved !== 'skip' &&
                        c.neighbours &&
                        c.neighbours.some((n) => n.key === saved)
                    ) {
                        defaults[c.sliver.key] = saved;
                    } else {
                        defaults[c.sliver.key] = 'skip';
                    }
                }
                this.decisions = { ...defaults };
            },
        },
        selectedIndex() {
            this.renderCurrent();
        },
    },
    methods: {
        neighbourColor(i) {
            return NEIGHBOUR_COLORS[i % NEIGHBOUR_COLORS.length];
        },
        statusClass(c) {
            if (this.decisions[c.sliver.key] === 'skip') return 'status-skip';
            if (this.decisions[c.sliver.key]) return 'status-merge';
            return 'status-none';
        },
        statusIcon(c) {
            if (this.decisions[c.sliver.key] === 'skip') return 'bi-x-circle';
            if (this.decisions[c.sliver.key]) return 'bi-check-circle';
            return 'bi-dash-circle';
        },
        toggleMinimise() {
            this.windowMode =
                this.windowMode === 'minimized' ? 'normal' : 'minimized';
        },
        toggleMaximise() {
            this.windowMode =
                this.windowMode === 'maximized' ? 'normal' : 'maximized';
        },
        initMap() {
            // Context layer (all cut polygons, outline-only) sits underneath.
            this.contextSource = new VectorSource();
            this.contextLayer = new VectorLayer({
                source: this.contextSource,
                style: new Style({
                    fill: new Fill({ color: 'rgba(255, 255, 255, 0)' }),
                    stroke: new Stroke({
                        color: '#7a8088',
                        width: 1,
                        lineDash: [4, 4],
                    }),
                }),
            });

            this.vectorSource = new VectorSource();
            const layer = new VectorLayer({
                source: this.vectorSource,
                style: (feature) => {
                    const kind = feature.get('kind');
                    if (kind === 'sliver') {
                        return new Style({
                            fill: new Fill({
                                color: 'rgba(220, 53, 69, 0.45)',
                            }),
                            stroke: new Stroke({ color: '#dc3545', width: 2 }),
                        });
                    }
                    const idx = feature.get('neighbourIndex');
                    const color =
                        NEIGHBOUR_COLORS[idx % NEIGHBOUR_COLORS.length];
                    return new Style({
                        fill: new Fill({ color: this.hexToRgba(color, 0.35) }),
                        stroke: new Stroke({ color: color, width: 2 }),
                        text: new Text({
                            text: String(idx + 1),
                            font: 'bold 14px sans-serif',
                            fill: new Fill({ color: '#111' }),
                            stroke: new Stroke({ color: '#ffffff', width: 4 }),
                            overflow: true,
                        }),
                    });
                },
            });
            this.map = new Map({
                target: this.$refs.mapEl,
                layers: [this.contextLayer, layer],
                controls: [],
                view: new View({
                    projection: 'EPSG:3857',
                    zoom: 1,
                    center: [0, 0],
                }),
            });
        },
        hexToRgba(hex, alpha) {
            const r = parseInt(hex.slice(1, 3), 16);
            const g = parseInt(hex.slice(3, 5), 16);
            const b = parseInt(hex.slice(5, 7), 16);
            return `rgba(${r}, ${g}, ${b}, ${alpha})`;
        },
        renderCurrent() {
            if (!this.map || !this.current) return;
            this.vectorSource.clear();
            this.contextSource.clear();
            const gj = new GeoJSON();

            const sliverGeom = gj.readGeometry(this.current.sliver.geometry, {
                dataProjection: 'EPSG:4326',
                featureProjection: 'EPSG:3857',
            });
            const sliverFeature = new Feature({ geometry: sliverGeom });
            sliverFeature.set('kind', 'sliver');
            this.vectorSource.addFeature(sliverFeature);
            this.sliverFeature = sliverFeature;

            this.current.neighbours.forEach((n, i) => {
                const nGeom = gj.readGeometry(n.geometry, {
                    dataProjection: 'EPSG:4326',
                    featureProjection: 'EPSG:3857',
                });
                const nFeature = new Feature({ geometry: nGeom });
                nFeature.set('kind', 'neighbour');
                nFeature.set('neighbourIndex', i);
                this.vectorSource.addFeature(nFeature);
            });

            // Context outlines for this iteration (all cut polygons).
            const ctx = this.contexts[this.current.iteration] || [];
            ctx.forEach((geom) => {
                const cGeom = gj.readGeometry(geom, {
                    dataProjection: 'EPSG:4326',
                    featureProjection: 'EPSG:3857',
                });
                this.contextSource.addFeature(new Feature({ geometry: cGeom }));
            });

            this.zoomToGeometry();
            this.renderPost();
        },
        zoomBy(delta) {
            if (!this.map) return;
            const view = this.map.getView();
            view.setZoom((view.getZoom() || 1) + delta);
        },
        zoomToGeometry() {
            if (!this.map || !this.vectorSource) return;
            const extent = this.vectorSource.getExtent();
            if (extent && extent.every((v) => isFinite(v))) {
                this.map.getView().fit(extent, {
                    padding: [30, 30, 30, 30],
                    duration: 250,
                });
            }
        },
        zoomToSliver() {
            if (!this.map || !this.sliverFeature) return;
            const extent = this.sliverFeature.getGeometry().getExtent();
            if (extent && extent.every((v) => isFinite(v))) {
                const opts = { padding: [60, 60, 60, 60], duration: 250 };
                this.map.getView().fit(extent, opts);
                // Keep the post-merge map at the same viewpoint/zoom so the two
                // areas can be compared side-by-side.
                if (this.postMap) {
                    this.postMap.getView().fit(extent, opts);
                }
            }
        },
        toggleContext() {
            this.showContext = !this.showContext;
            if (this.contextLayer) {
                this.contextLayer.setVisible(this.showContext);
            }
        },
        initPostMap() {
            this.postSource = new VectorSource();
            const layer = new VectorLayer({
                source: this.postSource,
                style: new Style({
                    fill: new Fill({ color: 'rgba(25, 135, 84, 0.45)' }),
                    stroke: new Stroke({ color: '#198754', width: 2 }),
                }),
            });
            this.postMap = new Map({
                target: this.$refs.postMapEl,
                layers: [layer],
                controls: [],
                view: new View({
                    projection: 'EPSG:3857',
                    zoom: 1,
                    center: [0, 0],
                }),
            });
        },
        renderPost() {
            if (!this.postMap || !this.postSource || !this.current) return;
            this.postSource.clear();
            const gj = new GeoJSON();
            const iters = this.processedIters[this.current.iteration] || [];
            iters.forEach((f) => {
                if (!f.geometry) return;
                const geom = gj.readGeometry(f.geometry, {
                    dataProjection: 'EPSG:4326',
                    featureProjection: 'EPSG:3857',
                });
                this.postSource.addFeature(new Feature({ geometry: geom }));
            });
            const extent = this.postSource.getExtent();
            if (extent && extent.every((v) => isFinite(v))) {
                this.postMap.getView().fit(extent, {
                    padding: [20, 20, 20, 20],
                    duration: 200,
                });
            }
        },
        decisionText(c) {
            if (c.type === 'auto') {
                return 'Auto-merged into its longest-boundary neighbour';
            }
            const d = this.decisions[c.sliver.key];
            if (!d || d === 'skip') return 'Do not merge';
            const idx = (c.neighbours || []).findIndex((n) => n.key === d);
            return idx >= 0
                ? `Merged into Neighbour #${idx + 1}`
                : 'Do not merge';
        },
        async confirmAndSave() {
            // Prompt to save before navigating away from a modified sliver.
            const result = await Swal.fire({
                icon: 'question',
                title: 'Save changes?',
                text: 'Save the selected decision for this sliver before moving on?',
                showCancelButton: true,
                confirmButtonText: 'Save & Continue',
                cancelButtonText: 'Cancel',
                confirmButtonColor: '#28a745',
                cancelButtonColor: '#6c757d',
            });
            if (!result.isConfirmed) return false;
            this.dirty = false;
            return true;
        },
        async selectSliver(i) {
            if (i === this.selectedIndex) return;
            if (this.dirty && !(await this.confirmAndSave())) return;
            this.selectedIndex = i;
        },
        async prev() {
            if (this.selectedIndex <= 0) return;
            if (this.dirty && !(await this.confirmAndSave())) return;
            this.selectedIndex--;
        },
        async next() {
            if (this.selectedIndex >= this.allSlivers.length - 1) return;
            if (this.dirty && !(await this.confirmAndSave())) return;
            this.selectedIndex++;
        },
        async requestClose() {
            if (this.hasChanges) {
                const result = await Swal.fire({
                    icon: 'question',
                    title: 'Save sliver decisions?',
                    text: 'Save your selections so they are remembered when you reopen this review?',
                    showCancelButton: true,
                    showDenyButton: true,
                    confirmButtonText: 'Save & Close',
                    denyButtonText: 'Discard & Close',
                    cancelButtonText: 'Cancel',
                    confirmButtonColor: '#28a745',
                    denyButtonColor: '#dc3545',
                    cancelButtonColor: '#6c757d',
                });
                if (result.isConfirmed) {
                    this.$emit('save', { ...this.decisions });
                } else if (result.isDenied) {
                    this.$emit('cancel');
                }
                return;
            }
            this.$emit('cancel');
        },
        submit() {
            // Only prompted slivers carry decisions; auto-mergeable ones are
            // auto-merged by the backend.
            this.$emit('complete', { ...this.decisions });
        },
    },
    mounted() {
        this.initMap();
        if (this.showPostMap) {
            this.initPostMap();
        }
        this.renderCurrent();
    },
};
</script>

<style scoped>
.sliver-review {
    display: flex;
    flex-direction: column;
    border: 1px solid #dee2e6;
    border-radius: 0.5rem;
    overflow: hidden;
    height: 100%;
    background: #fff;
}
.sliver-review.maximized {
    position: fixed;
    inset: 0;
    z-index: 2000;
    border-radius: 0;
}
.sliver-review-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    padding: 0.75rem 1rem;
    background: #2c3e50;
    color: #fff;
}
.sliver-review-header-title h4 {
    margin: 0;
}
.sliver-review-header .text-muted {
    color: #cdd5dc !important;
}
.window-controls {
    display: flex;
    gap: 0.25rem;
}
.window-btn {
    background: transparent;
    border: none;
    color: #cdd5dc;
    padding: 0.2rem 0.5rem;
    border-radius: 0.25rem;
    cursor: pointer;
    font-size: 0.9rem;
}
.window-btn:hover {
    background: rgba(255, 255, 255, 0.15);
    color: #fff;
}
.window-btn-close:hover {
    background: #dc3545;
    color: #fff;
}

.sliver-review-body {
    display: flex;
    flex: 1;
    min-height: 0;
}

/* Left panel */
.sliver-list-panel {
    width: 260px;
    min-width: 260px;
    border-right: 1px solid #dee2e6;
    display: flex;
    flex-direction: column;
    background: #f8f9fa;
}
.sliver-list-title {
    padding: 0.5rem 0.75rem;
    font-weight: 600;
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #6c757d;
    border-bottom: 1px solid #dee2e6;
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
}
.legend {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-weight: 400;
    text-transform: none;
    letter-spacing: 0;
    font-size: 0.72rem;
}
.legend-item {
    display: inline-block;
    width: 12px;
    height: 12px;
    border-radius: 2px;
}
.legend-prompt {
    background: #fff3cd;
    border: 1px solid #ffc107;
}
.legend-auto {
    background: #d1e7dd;
    border: 1px solid #198754;
}
.sliver-list {
    overflow-y: auto;
    flex: 1;
    min-height: 0;
}
.sliver-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    width: 100%;
    text-align: left;
    padding: 0.5rem 0.6rem;
    border: none;
    border-bottom: 1px solid #e9ecef;
    cursor: pointer;
}
.sliver-item.sliver-prompt {
    background: #fff3cd;
}
.sliver-item.sliver-auto {
    background: #d1e7dd;
}
.sliver-item.active {
    box-shadow: inset 3px 0 0 #2c7fb8;
    background: #e7f1fb;
}
.sliver-item-label {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
}
.sliver-item-type i {
    font-size: 0.85rem;
}
.sliver-prompt .sliver-item-type i {
    color: #b8860b;
}
.sliver-auto .sliver-item-type i {
    color: #198754;
}
.sliver-item-status.status-merge i {
    color: #198754;
}
.sliver-item-status.status-skip i {
    color: #dc3545;
}
.sliver-item-status.status-none i {
    color: #adb5bd;
}

/* Right panel (map + decision) */
.sliver-map-panel {
    flex: 1;
    display: flex;
    flex-direction: column;
    min-width: 0;
}
.maps-row {
    flex: 1;
    min-height: 0;
    display: flex;
}
.maps-row .map-wrapper {
    flex: 1;
    min-width: 0;
    border-right: 1px solid #dee2e6;
}
.maps-row .map-wrapper:last-child {
    border-right: none;
}
.map-label {
    position: absolute;
    top: 0.5rem;
    left: 50%;
    transform: translateX(-50%);
    z-index: 11;
    background: rgba(44, 62, 80, 0.85);
    color: #fff;
    font-size: 0.75rem;
    font-weight: 600;
    padding: 2px 10px;
    border-radius: 999px;
    pointer-events: none;
}
.map-wrapper {
    position: relative;
    flex: 1;
    min-height: 0;
}
.sliver-map {
    position: absolute;
    inset: 0;
}
.map-controls {
    position: absolute;
    top: 0.5rem;
    left: 0.5rem;
    z-index: 10;
    display: flex;
    flex-direction: column;
    gap: 2px;
    background: #fff;
    border-radius: 0.3rem;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.3);
    overflow: hidden;
}
.map-ctrl-btn {
    width: 30px;
    height: 30px;
    border: none;
    background: #fff;
    color: #333;
    cursor: pointer;
    font-size: 0.85rem;
    line-height: 1;
    display: flex;
    align-items: center;
    justify-content: center;
}
.map-ctrl-btn:hover {
    background: #e9ecef;
}
.map-ctrl-btn.active {
    background: #cfe2ff;
    color: #084298;
}

.decision-panel {
    border-top: 1px solid #dee2e6;
    padding: 0.65rem 0.9rem;
    max-height: 42%;
    overflow-y: auto;
}
.decision-prompt {
    font-weight: 600;
    margin-bottom: 0.5rem;
}
.decision-readonly {
    display: flex;
    align-items: center;
    padding: 0.5rem 0.75rem;
    background: #f1f3f5;
    border: 1px solid #dee2e6;
    border-radius: 0.3rem;
    font-size: 0.95rem;
}
.decision-option {
    display: flex;
    align-items: center;
    padding: 0.35rem 0.5rem;
    border-radius: 0.3rem;
    cursor: pointer;
    border: 1px solid transparent;
}
.decision-option:hover {
    background: #f1f3f5;
}
.decision-option.selected {
    background: #e7f1fb;
    border-color: #2c7fb8;
}
.decision-option input {
    margin-right: 0.5rem;
}
.decision-label {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    flex-wrap: wrap;
}
.neighbour-swatch {
    display: inline-block;
    width: 12px;
    height: 12px;
    border-radius: 2px;
}

.sliver-review-footer {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    padding: 0.6rem 0.9rem;
    border-top: 1px solid #dee2e6;
    background: #f8f9fa;
}

/* Scrollbar styling for the sliver list */
.sliver-list::-webkit-scrollbar {
    width: 10px;
}
.sliver-list::-webkit-scrollbar-track {
    background: #f1f3f5;
}
.sliver-list::-webkit-scrollbar-thumb {
    background: #adb5bd;
    border-radius: 5px;
    border: 2px solid #f1f3f5;
}
.sliver-list::-webkit-scrollbar-thumb:hover {
    background: #868e96;
}

@media (max-width: 768px) {
    .sliver-review-body {
        flex-direction: column;
    }
    .sliver-list-panel {
        width: 100%;
        min-width: 0;
        border-right: none;
        border-bottom: 1px solid #dee2e6;
        max-height: 200px;
    }
}
</style>
