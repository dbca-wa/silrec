<template>
    <div>
        <div v-if="$route.query.debug?.toLowerCase() === 'true'">
            src/components/common/component_map.vue
        </div>
        <div class="map-container" :class="{ maximised: isMaximised }">
            <div ref="mapContainer" class="map"></div>

            <!-- Layer control popup -->
            <div v-if="showLayerControl" class="layer-control-popup">
                <div class="popup-header">
                    <h3>Layers</h3>
                    <button @click="showLayerControl = false" class="close-btn">
                        ×
                    </button>
                </div>
                <div class="layer-list">
                    <div class="layer-item">
                        <label>
                            <input
                                type="checkbox"
                                v-model="layer1Visible"
                                @change="toggleLayer('layer1')"
                            />
                            <span class="layer-label">
                                Shapefile Layer
                                <span
                                    v-if="layer1FeatureCount > 0"
                                    class="feature-count-badge"
                                    >{{ layer1FeatureCount }}</span
                                >
                            </span>
                        </label>
                    </div>
                    <div class="layer-item" v-if="hasLayer2">
                        <label>
                            <input
                                type="checkbox"
                                v-model="layer2Visible"
                                @change="toggleLayer('layer2')"
                            />
                            <span class="layer-label">
                                Pre-processed (current) Layer
                                <span
                                    v-if="layer2FeatureCount > 0"
                                    class="feature-count-badge"
                                    >{{ layer2FeatureCount }}</span
                                >
                            </span>
                        </label>
                    </div>
                    <div class="layer-item" v-if="hasLayer3">
                        <label>
                            <input
                                type="checkbox"
                                v-model="layer3Visible"
                                @change="toggleLayer('layer3')"
                            />
                            <span class="layer-label">
                                Processed Layer
                                <span
                                    v-if="layer3FeatureCount > 0"
                                    class="feature-count-badge"
                                    >{{ layer3FeatureCount }}</span
                                >
                            </span>
                        </label>
                    </div>
                    <!-- New Layer 4 with nested radio buttons -->
                    <div class="layer-item" v-if="hasLayer4">
                        <label>
                            <input
                                type="checkbox"
                                v-model="layer4Visible"
                                @change="toggleLayer('layer4')"
                            />
                            <span class="layer-label">
                                <span class="layer-label-text">
                                    Geometry Collections
                                    <button
                                        class="reconcile-icon-btn"
                                        @click.stop="openReconciliation"
                                        title="Reverse out the original polygon areas and verify area conservation"
                                    >
                                        <i class="bi bi-calculator"></i>
                                    </button>
                                    <button
                                        class="reconcile-icon-btn"
                                        @click.stop="exportShapefileReport"
                                        title="Export shapefile processing report (.docx)"
                                    >
                                        <i
                                            class="bi bi-file-earmark-arrow-down"
                                        ></i>
                                    </button>
                                </span>
                                <span
                                    v-if="layer4FeatureCount > 0"
                                    class="feature-count-badge"
                                    >{{ layer4FeatureCount }}</span
                                >
                            </span>
                        </label>

                        <!-- Nested radio buttons for geometry collections -->
                        <div v-if="layer4Visible" class="nested-radio-group">
                            <div
                                v-for="(geometry, index) in geometryCollections"
                                :key="index"
                                class="radio-item"
                            >
                                <div class="geometry-item-header">
                                    <div class="radio-label">
                                        <input
                                            type="radio"
                                            :value="index"
                                            v-model="selectedGeometryIndex"
                                            @change="
                                                toggleGeometryCollection(index)
                                            "
                                        />
                                        <span
                                            >Polygon {{ index + 1 }} ({{
                                                index + 1
                                            }}st iter)</span
                                        >
                                    </div>
                                    <button
                                        v-if="
                                            geometry.cht_init ||
                                            geometry.cht_new
                                        "
                                        @click="openChtDialog(index)"
                                        class="cht-link-btn"
                                        title="View Cohort Data"
                                    >
                                        <i class="bi bi-table"></i>
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Feature info popup -->
            <div
                v-if="selectedFeature"
                class="feature-popup"
                :style="popupStyle"
            >
                <div class="popup-header">
                    <h3>Feature Details</h3>
                    <button @click="closeFeaturePopup" class="close-btn">
                        ×
                    </button>
                </div>
                <div class="feature-content">
                    <!-- Basic attributes table -->
                    <table class="feature-table basic-attributes">
                        <tbody>
                            <tr v-for="field in displayFields" :key="field.key">
                                <th class="field-label">{{ field.label }}:</th>
                                <td class="field-value">
                                    {{
                                        getFeatureValue(
                                            selectedFeature,
                                            field.key
                                        )
                                    }}
                                </td>
                            </tr>
                        </tbody>
                    </table>

                    <!-- Information icon toggle -->
                    <div class="info-toggle-section">
                        <button
                            class="info-toggle-btn"
                            @click="showAdditionalInfo = !showAdditionalInfo"
                            :title="
                                showAdditionalInfo
                                    ? 'Hide additional details'
                                    : 'Show additional details'
                            "
                        >
                            <svg
                                width="14"
                                height="14"
                                viewBox="0 0 24 24"
                                fill="currentColor"
                            >
                                <path
                                    d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-6h2v6zm0-8h-2V7h2v2z"
                                />
                            </svg>
                            <span class="toggle-text">
                                {{
                                    showAdditionalInfo
                                        ? 'Less details'
                                        : 'More details...'
                                }}
                            </span>
                        </button>
                    </div>

                    <!-- Additional attributes in table layout -->
                    <div
                        v-if="showAdditionalInfo && additionalFields.length > 0"
                        class="additional-attributes"
                    >
                        <table class="feature-table basic-attributes">
                            <tbody>
                                <tr
                                    v-for="field in additionalFields"
                                    :key="field.key"
                                >
                                    <th class="field-label">
                                        {{ field.label }}:
                                    </th>
                                    <td class="field-value">
                                        {{
                                            getFeatureValue(
                                                selectedFeature,
                                                field.key
                                            )
                                        }}
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>

            <!-- CHT Data Dialog -->
            <div
                v-if="showChtDialog && currentChtData"
                class="cht-dialog-overlay"
                @click="showChtDialog = false"
            >
                <div class="cht-dialog" @click.stop>
                    <div class="popup-header">
                        <h3>
                            Cohort Data - Polygon
                            {{ selectedGeometryIndex + 1 }}
                        </h3>
                        <div class="header-actions">
                            <button
                                @click="exportChtToExcel"
                                class="export-excel-btn"
                                title="Export to Excel"
                            >
                                <svg
                                    width="16"
                                    height="16"
                                    viewBox="0 0 24 24"
                                    fill="currentColor"
                                    style="margin-right: 4px"
                                >
                                    <path
                                        d="M19.5 3.5L18 2l-1.5 1.5L15 2l-1.5 1.5L12 2l-1.5 1.5L9 2 7.5 3.5 6 2v14h13.5V2zM15 17H9v-1.5h6zm0-3.5H9V12h6zm0-3.5H9V8.5h6z"
                                    />
                                </svg>
                                Export Excel
                            </button>
                            <button
                                @click="showChtDialog = false"
                                class="close-btn"
                            >
                                ×
                            </button>
                        </div>
                    </div>

                    <div class="cht-content">
                        <!-- CHT Init Table -->
                        <div
                            class="cht-table-section"
                            v-if="currentChtData.cht_init"
                        >
                            <h4>Initial - 'Polygon - AC2P - Cohort'</h4>
                            <div class="table-container">
                                <table class="cht-table">
                                    <thead>
                                        <tr>
                                            <th
                                                v-for="key in getChtInitKeys(
                                                    currentChtData.cht_init
                                                )"
                                                :key="'init-' + key"
                                            >
                                                {{ key }}
                                            </th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <tr
                                            v-for="(row, index) in parseChtData(
                                                currentChtData.cht_init
                                            )"
                                            :key="'init-row-' + index"
                                        >
                                            <td
                                                v-for="key in getChtInitKeys(
                                                    currentChtData.cht_init
                                                )"
                                                :key="
                                                    'init-' + key + '-' + index
                                                "
                                            >
                                                {{ row[key] }}
                                            </td>
                                        </tr>
                                    </tbody>
                                </table>
                            </div>
                        </div>

                        <!-- CHT New Table -->
                        <div
                            class="cht-table-section"
                            v-if="currentChtData.cht_new"
                        >
                            <h4>New - 'Polygon - AC2P - Cohort'</h4>
                            <div class="table-container">
                                <table class="cht-table">
                                    <thead>
                                        <tr>
                                            <th
                                                v-for="key in getChtNewKeys(
                                                    currentChtData.cht_new
                                                )"
                                                :key="'new-' + key"
                                            >
                                                {{ key }}
                                            </th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <tr
                                            v-for="(row, index) in parseChtData(
                                                currentChtData.cht_new
                                            )"
                                            :key="'new-row-' + index"
                                        >
                                            <td
                                                v-for="key in getChtNewKeys(
                                                    currentChtData.cht_new
                                                )"
                                                :key="
                                                    'new-' + key + '-' + index
                                                "
                                            >
                                                {{ row[key] }}
                                            </td>
                                        </tr>
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Area Reconciliation Dialog -->
            <div
                v-if="showReconciliation"
                class="cht-dialog-overlay"
                @click="showReconciliation = false"
            >
                <div class="cht-dialog reconcile-dialog" @click.stop>
                    <div class="popup-header">
                        <h3>
                            Area Reconciliation
                            <span
                                class="help-tip"
                                data-tip="OK = pieces sum to the original within 0.01 ha. MISMATCH = a sliver was auto-merged into a neighbouring polygon (longest shared boundary), so that area moved to another polygon"
                            >
                                <i class="bi bi-question-circle"></i>
                            </span>
                        </h3>
                        <div class="header-actions">
                            <button
                                @click="showReconciliation = false"
                                class="close-btn"
                            >
                                ×
                            </button>
                        </div>
                    </div>
                    <div class="cht-content">
                        <div
                            v-if="reconciliationLoading"
                            class="reconcile-loading"
                        >
                            <i class="bi bi-arrow-repeat me-1"></i>
                            Calculating...
                        </div>
                        <div
                            v-else-if="
                                reconciliationData && reconciliationData.error
                            "
                            class="reconcile-error"
                        >
                            {{ reconciliationData.error }}
                        </div>
                        <div
                            v-else-if="
                                reconciliationData && reconciliationData.rows
                            "
                        >
                            <div class="reconcile-summary">
                                <span class="badge bg-secondary">
                                    Originals:
                                    {{
                                        reconciliationData.summary
                                            .total_originals
                                    }}
                                </span>
                                <span class="badge bg-success">
                                    Passed:
                                    {{ reconciliationData.summary.passed }}
                                </span>
                                <span class="badge bg-danger">
                                    Failed:
                                    {{ reconciliationData.summary.failed }}
                                </span>
                                <span
                                    v-if="reconciliationData.summary.unchecked"
                                    class="badge bg-warning text-dark"
                                >
                                    Unchecked:
                                    {{ reconciliationData.summary.unchecked }}
                                </span>
                            </div>

                            <div class="table-container">
                                <table class="cht-table">
                                    <thead>
                                        <tr>
                                            <th>Original Polygon</th>
                                            <th>Original Area (ha)</th>
                                            <th>Sum of Pieces (ha)</th>
                                            <th>Diff (ha)</th>
                                            <th>Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <tr
                                            v-for="row in reconciliationData.rows"
                                            :key="row.orig_polygon_id"
                                        >
                                            <td>
                                                {{ row.name || '' }}
                                                ({{ row.orig_polygon_id }})
                                            </td>
                                            <td>
                                                {{
                                                    formatReconcileArea(
                                                        row.area_ha_orig
                                                    )
                                                }}
                                            </td>
                                            <td>
                                                {{
                                                    formatReconcileArea(
                                                        row.sum_area_ha
                                                    )
                                                }}
                                            </td>
                                            <td>
                                                {{
                                                    formatReconcileDiff(
                                                        row.diff
                                                    )
                                                }}
                                            </td>
                                            <td>
                                                <span
                                                    v-if="row.pass === true"
                                                    class="badge bg-success"
                                                    >OK</span
                                                >
                                                <span
                                                    v-else-if="
                                                        row.pass === false
                                                    "
                                                    class="badge bg-danger"
                                                    >MISMATCH</span
                                                >
                                                <span
                                                    v-else
                                                    class="badge bg-warning text-dark"
                                                    >N/A</span
                                                >
                                            </td>
                                        </tr>
                                    </tbody>
                                    <tfoot>
                                        <tr class="reconcile-total-row">
                                            <td>Total</td>
                                            <td>
                                                {{
                                                    formatReconcileArea(
                                                        reconciliationTotals.originalArea
                                                    )
                                                }}
                                            </td>
                                            <td>
                                                {{
                                                    formatReconcileArea(
                                                        reconciliationTotals.sumPieces
                                                    )
                                                }}
                                            </td>
                                            <td>
                                                {{
                                                    formatReconcileDiff(
                                                        reconciliationTotals.diff
                                                    )
                                                }}
                                            </td>
                                            <td></td>
                                        </tr>
                                    </tfoot>
                                </table>
                            </div>

                            <h4 class="reconcile-subhead">
                                Piece breakdown
                                <span
                                    class="help-tip"
                                    data-tip="Each resulting sub-polygon after the cut, with its current area and the cohort/objective now assigned to it. Summing the pieces for one original polygon gives the 'Sum of Pieces' figure."
                                >
                                    <i class="bi bi-question-circle"></i>
                                </span>
                            </h4>
                            <div class="table-container">
                                <table class="cht-table">
                                    <thead>
                                        <tr>
                                            <th>Original</th>
                                            <th>Piece Polygon</th>
                                            <th>Area (ha)</th>
                                            <th>Cohort</th>
                                            <th>Objective</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <template
                                            v-for="row in reconciliationData.rows"
                                            :key="
                                                'pieces-' + row.orig_polygon_id
                                            "
                                        >
                                            <tr
                                                v-for="piece in row.pieces"
                                                :key="
                                                    row.orig_polygon_id +
                                                    '-' +
                                                    piece.polygon_id
                                                "
                                            >
                                                <td>
                                                    {{ row.orig_polygon_id }}
                                                </td>
                                                <td>{{ piece.polygon_id }}</td>
                                                <td>
                                                    {{
                                                        formatReconcileArea(
                                                            piece.area_ha
                                                        )
                                                    }}
                                                </td>
                                                <td>
                                                    {{ piece.cohort_id }}
                                                </td>
                                                <td>
                                                    {{ piece.obj_code || '' }}
                                                </td>
                                            </tr>
                                        </template>
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Map control buttons -->
            <div class="map-controls">
                <button
                    class="control-btn maximise-btn"
                    @click="toggleMaximise"
                    :title="isMaximised ? 'Minimise map' : 'Maximise map'"
                >
                    <svg
                        width="16"
                        height="16"
                        viewBox="0 0 24 24"
                        fill="currentColor"
                    >
                        <path
                            v-if="!isMaximised"
                            d="M7 14H5v5h5v-2H7v-3zm-2-4h2V7h3V5H5v5zm12 7h-3v2h5v-5h-2v3zM14 5v2h3v3h2V5h-5z"
                        />
                        <path
                            v-if="isMaximised"
                            d="M5 16h3v3h2v-5H5v2zm3-8H5v2h5V5H8v3zm6 11h2v-3h3v-2h-5v5zm2-11V5h-2v5h5V8h-3z"
                        />
                    </svg>
                </button>

                <button
                    class="control-btn zoom-to-layer-btn"
                    @click="zoomToActiveLayer"
                    :title="getZoomToLayerTitle"
                >
                    <svg
                        width="16"
                        height="16"
                        viewBox="0 0 24 24"
                        fill="currentColor"
                    >
                        <path
                            d="M15.5 14h-.79l-.28-.27C15.41 12.59 16 11.11 16 9.5 16 5.91 13.09 3 9.5 3S3 5.91 3 9.5 5.91 16 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z"
                        />
                        <path d="M12 10h-2v2H9v-2H7V9h2V7h1v2h2v1z" />
                    </svg>
                </button>

                <button
                    class="control-btn layer-control-btn"
                    @click="showLayerControl = !showLayerControl"
                    title="Toggle Layers"
                >
                    <svg
                        width="16"
                        height="16"
                        viewBox="0 0 24 24"
                        fill="currentColor"
                    >
                        <path
                            d="M3 17v2h6v-2H3zM3 5v2h10V5H3zm10 16v-2h8v-2h-8v-2h-2v6h2zM7 9v2H3v2h4v2h2V9H7zm14 4v-2H11v2h10zm-6-4h2V7h4V5h-4V3h-2v6z"
                        />
                    </svg>
                </button>

                <MergePolygonTool
                    v-if="hasLayer3 && showMergePolygonTool"
                    :map="map"
                    :layer3="layer3"
                    :hasLayer3="hasLayer3"
                    :proposalId="currentProposalId"
                    :highlightStyle="highlightStyle"
                    @update-processed-geometry="handleProcessedGeometryUpdate"
                    @disable-select-interaction="disableSelectInteraction"
                    @enable-select-interaction="enableSelectInteraction"
                />

                <CutPolygonTool
                    v-if="hasLayer3 && showCutPolygonTool"
                    :map="map"
                    :layer3="layer3"
                    :hasLayer3="hasLayer3"
                    :proposalId="currentProposalId"
                    :highlightStyle="highlightStyle"
                    @update-processed-geometry="handleProcessedGeometryUpdate"
                    @disable-select-interaction="disableSelectInteraction"
                    @enable-select-interaction="enableSelectInteraction"
                    @clear-selection="clearCutSelection"
                />
            </div>
        </div>

        <div>
            <PolygonCohortTable
                ref="polygonCohortTable"
                :proposalId="currentProposalId"
                :initialVisible="showDataTable"
                :readonly="polygonCohortReadonly"
                :processingStatus="processingStatus"
                @polygon-selected="onPolygonSelected"
                @zoom-to-polygon="onZoomToPolygon"
            />
        </div>
    </div>
</template>

<script>
import 'ol/ol.css';
import Map from 'ol/Map';
import View from 'ol/View';
import GeoJSON from 'ol/format/GeoJSON';
import VectorLayer from 'ol/layer/Vector';
import VectorSource from 'ol/source/Vector';
import { Style, Fill, Stroke } from 'ol/style';
import { fromLonLat } from 'ol/proj';
import TileLayer from 'ol/layer/Tile';
import OSM from 'ol/source/OSM';
import { Select } from 'ol/interaction';
import { singleClick } from 'ol/events/condition';
import * as XLSX from 'xlsx-js-style';
import * as turf from '@turf/turf';
import PolygonCohortTable from '@/components/common/table_polygon_cohort.vue';
import MergePolygonTool from '@/components/common/merge_polygon_tool.vue';
import CutPolygonTool from '@/components/common/cut_polygon_tool.vue';
import { helpers } from '@/utils/hooks';

export default {
    name: 'MapComponent',
    components: {
        PolygonCohortTable,
        MergePolygonTool,
        CutPolygonTool,
    },
    props: {
        proposalId: {
            type: [Number, String],
            default: null,
        },
        proposalIds: {
            type: Array,
            default: () => [-1],
        },
        featureCollection: {
            type: Object,
            default: null,
        },
        featureCollection2: {
            type: Object,
            default: null,
        },
        featureCollection3: {
            type: Object,
            default: null,
        },
        featureCollection4: {
            type: Array,
            default: () => [],
        },
        context: {
            type: Object,
            default: null,
        },
        polygonCohortReadonly: {
            type: Boolean,
            default: false,
        },
        processingStatus: {
            type: String,
            default: null,
        },
    },
    emits: [
        'refresh-from-response',
        'update-processed-geometry',
        'refresh-datatable',
    ],
    data() {
        return {
            map: null,
            layer1: null,
            layer2: null,
            layer3: null,
            layer4: null,
            layer1Visible: true,
            layer2Visible: true,
            layer3Visible: true,
            layer4Visible: false,
            showLayerControl: false,
            hasLayer2: false,
            hasLayer3: false,
            hasLayer4: false,
            selectedFeature: null,
            selectInteraction: null,
            showAdditionalInfo: false,
            isMaximised: false,
            mapHeight: 600, // Default map height (matches .map-container)
            geometryCollections: [],
            selectedGeometryIndex: null,
            highlightStyle: new Style({
                fill: new Fill({
                    color: 'rgba(255, 255, 0, 0.6)',
                }),
                stroke: new Stroke({
                    color: 'rgba(255, 255, 0, 1)',
                    width: 3,
                }),
            }),
            layer4Style: function (feature) {
                const polyType = feature.get('poly_type');
                const baseColor = 'rgba(255, 255, 255, 0.6)';
                const defaultColor = 'rgba(100, 100, 100, 0.5)';

                return new Style({
                    fill: new Fill({
                        color: polyType === 'BASE' ? baseColor : defaultColor,
                    }),
                    stroke: new Stroke({
                        color: 'rgba(255, 165, 0, 0.8)',
                        width: 2,
                    }),
                });
            },
            showChtDialog: false,
            currentChtData: null,
            currentProposalId: null,
            showReconciliation: false,
            reconciliationData: null,
            reconciliationLoading: false,
            showDataTable: true,
            selectedPolygonId: null,
            polygonHighlightLayer: null,

            // Merge mode properties removed, now handled by child component

            // Flag to prevent multiple initializations
            mapInitialized: false,

            // Global click handler reference for cleanup
            globalClickHandler: null,

            // Feature counts
            layer1FeatureCount: 0,
            layer2FeatureCount: 0,
            layer3FeatureCount: 0,
            layer4FeatureCount: 0,

            displayFields: [
                { key: 'Block', label: 'Block' },
                { key: 'Compno', label: 'Comp No' },
                { key: 'fea_id', label: 'FEA ID' },
                { key: 'Area', label: 'Area (ha)' },
                { key: 'obj_code', label: 'Objective Code' },
                { key: 'species', label: 'Species' },
                { key: 'target_ba_m2ha', label: 'Target BA (m²/ha)' },
                { key: 'resid_ba_m2ha', label: 'Residual BA (m²/ha)' },
            ],
            additionalFields: [
                { key: 'Region', label: 'Region' },
                { key: 'district', label: 'District' },
                { key: 'op_date', label: 'Operation Date (year)' },
                { key: 'regen_date', label: 'Regeneration Date (year)' },
                { key: 'resid_spha', label: 'Residual SPHA' },
                { key: 'target_spha', label: 'Target SPHA' },
                { key: 'polygon_id', label: 'Polygon ID' },
            ],
        };
    },
    computed: {
        showMergePolygonTool() {
            return helpers.getSilrecSetting('showMergePolygonTool', true);
        },
        showCutPolygonTool() {
            return helpers.getSilrecSetting('showCutPolygonTool', false);
        },
        reconciliationTotals() {
            if (!this.reconciliationData || !this.reconciliationData.rows) {
                return { originalArea: 0, sumPieces: 0, diff: 0 };
            }
            let originalArea = 0;
            let sumPieces = 0;
            let diff = 0;
            this.reconciliationData.rows.forEach((row) => {
                originalArea += Number(row.area_ha_orig) || 0;
                sumPieces += Number(row.sum_area_ha) || 0;
                diff += Number(row.diff) || 0;
            });
            return { originalArea, sumPieces, diff };
        },
        popupStyle() {
            // Calculate max height based on map container height
            const maxHeight = this.mapHeight * 0.8; // 80% of map height
            return {
                'max-height': `${maxHeight}px`,
                'overflow-y': 'auto',
            };
        },
        getZoomToLayerTitle() {
            if (
                this.hasLayer4 &&
                this.layer4Visible &&
                this.selectedGeometryIndex !== null
            ) {
                return `Zoom to Geometry ${this.selectedGeometryIndex + 1}`;
            } else if (this.hasLayer3 && this.layer3Visible) {
                return 'Zoom to Layer 3';
            } else if (this.hasLayer2 && this.layer2Visible) {
                return 'Zoom to Layer 2';
            } else {
                return 'Zoom to Layer 1';
            }
        },
    },
    watch: {
        featureCollection: {
            handler(newGeoJSON) {
                console.log('Feature collection updated:', newGeoJSON);
                this.updateLayer1(newGeoJSON);
                if (this.map) {
                    setTimeout(() => {
                        this.map.updateSize();
                    }, 100);
                }
                // Force refresh the map
                this.$nextTick(() => {
                    this.forceToRefreshMap();
                });
            },
            deep: true,
            immediate: true,
        },
        featureCollection2: {
            handler(newGeoJSON) {
                this.updateLayer2(newGeoJSON);
            },
            deep: true,
        },
        featureCollection3: {
            handler(newGeoJSON) {
                console.log(
                    'Feature collection3 updated, length:',
                    newGeoJSON?.features?.length
                );
                if (this.ignoreNextPropUpdate) {
                    console.log(
                        'Ignoring featureCollection3 update (merge just happened)'
                    );
                    this.ignoreNextPropUpdate = false;
                    return;
                }
                this.updateLayer3(newGeoJSON);

                // Refresh datatable when layer3 is updated
                this.refreshDataTable();
            },
            deep: true,
        },
        featureCollection4: {
            handler(newGeometryList) {
                console.log('featureCollection4 updated:', newGeometryList);
                this.updateLayer4(newGeometryList);
                if (this.layer4Visible && newGeometryList.length > 0) {
                    if (
                        this.selectedGeometryIndex === null ||
                        this.selectedGeometryIndex >= newGeometryList.length
                    ) {
                        this.selectedGeometryIndex = 0;
                    }
                    this.displayGeometryCollection(this.selectedGeometryIndex);
                } else if (newGeometryList.length === 0) {
                    this.selectedGeometryIndex = null;
                }
            },
            deep: true,
        },
        proposalId: {
            handler(newVal) {
                this.currentProposalId = this.ensureNumber(newVal);
            },
            immediate: true,
        },
        '$route.params.proposal_id': {
            handler(newVal) {
                if (newVal && !this.currentProposalId) {
                    this.currentProposalId = this.ensureNumber(newVal);
                }
            },
            immediate: true,
        },
        context: {
            handler(newVal) {
                if (newVal && newVal.id && !this.currentProposalId) {
                    this.currentProposalId = this.ensureNumber(newVal.id);
                }
            },
            deep: true,
            immediate: true,
        },
    },
    mounted() {
        console.log(
            'MapComponent mounted, container exists:',
            !!this.$refs.mapContainer
        );

        this.$nextTick(() => {
            this.initializeMapWithRetry();
        });
    },
    beforeUnmount() {
        console.log('MapComponent beforeDestroy');
        if (this.map) {
            if (this.globalClickHandler) {
                this.map.un('click', this.globalClickHandler);
            }
            this.map.setTarget(null);
        }
        window.removeEventListener('resize', this.handleResize);
        document.removeEventListener('keydown', this.handleEscape);
    },
    methods: {
        initializeMapWithRetry(retries = 5) {
            const container = this.$refs.mapContainer;
            if (!container) {
                console.warn('Map container ref not found');
                return;
            }
            const width = container.offsetWidth;
            const height = container.offsetHeight;
            console.log(`Map container dimensions: ${width}x${height}`);
            if (width > 0 && height > 0) {
                this.initializeMap();
            } else if (retries > 0) {
                console.log(
                    `Map container has zero dimensions, retrying... (${retries} left)`
                );
                setTimeout(() => {
                    this.initializeMapWithRetry(retries - 1);
                }, 100);
            } else {
                console.warn(
                    'Map container still has zero dimensions after retries, initializing anyway.'
                );
                this.initializeMap();
            }
        },

        // Method to refresh the datatable
        refreshDataTable() {
            console.log('Refreshing polygon cohort datatable');
            this.$emit('refresh-datatable');
            // Also directly call the table's refresh method if ref is available
            if (this.$refs.polygonCohortTable) {
                this.$nextTick(() => {
                    this.$refs.polygonCohortTable.refreshData();
                });
            }
        },

        async exportChtToExcel() {
            if (!this.currentChtData) return;

            try {
                const workbook = XLSX.utils.book_new();

                if (this.currentChtData.cht_init) {
                    const initData = this.parseChtData(
                        this.currentChtData.cht_init
                    );
                    if (initData.length > 0) {
                        const initWorksheet =
                            XLSX.utils.json_to_sheet(initData);
                        XLSX.utils.book_append_sheet(
                            workbook,
                            initWorksheet,
                            'Initial_Cohorts'
                        );
                    }
                }

                if (this.currentChtData.cht_new) {
                    const newData = this.parseChtData(
                        this.currentChtData.cht_new
                    );
                    if (newData.length > 0) {
                        const newWorksheet = XLSX.utils.json_to_sheet(newData);
                        XLSX.utils.book_append_sheet(
                            workbook,
                            newWorksheet,
                            'New_Cohorts'
                        );
                    }
                }

                const timestamp = new Date()
                    .toISOString()
                    .slice(0, 19)
                    .replace(/:/g, '-');
                const filename = `cohort_data_polygon_${this.selectedGeometryIndex + 1}_${timestamp}.xlsx`;

                XLSX.writeFile(workbook, filename);

                await swal.fire({
                    icon: 'success',
                    title: 'Export Successful',
                    text: `Data exported to ${filename}`,
                    timer: 3000,
                    showConfirmButton: false,
                    customClass: {
                        popup: 'swal2-popup-custom',
                    },
                });
            } catch (error) {
                console.error('Error exporting to Excel:', error);
                await swal.fire({
                    icon: 'error',
                    title: 'Export Failed',
                    text: 'Error exporting data to Excel. Please try again.',
                    confirmButtonText: 'OK',
                    customClass: {
                        popup: 'swal2-popup-custom',
                    },
                });
            }
        },

        openChtDialog(geometryIndex) {
            const geometry = this.geometryCollections[geometryIndex];
            if (geometry && (geometry.cht_init || geometry.cht_new)) {
                this.selectedGeometryIndex = geometryIndex;
                this.currentChtData = {
                    cht_init: geometry.cht_init,
                    cht_new: geometry.cht_new,
                };
                this.showChtDialog = true;
            }
        },

        parseChtData(chtJsonString) {
            try {
                const data = JSON.parse(chtJsonString);
                const keys = Object.keys(data);
                if (keys.length === 0) return [];

                const rowCount = data[keys[0]]
                    ? Object.keys(data[keys[0]]).length
                    : 0;
                const rows = [];

                for (let i = 0; i < rowCount; i++) {
                    const row = {};
                    keys.forEach((key) => {
                        row[key] = data[key] ? data[key][i] : null;
                    });
                    rows.push(row);
                }

                return rows;
            } catch (error) {
                console.error('Error parsing CHT data:', error);
                return [];
            }
        },

        getChtInitKeys(chtInitJson) {
            try {
                const data = JSON.parse(chtInitJson);
                return Object.keys(data);
            } catch (error) {
                return [];
            }
        },

        getChtNewKeys(chtNewJson) {
            try {
                const data = JSON.parse(chtNewJson);
                return Object.keys(data);
            } catch (error) {
                return [];
            }
        },

        async openReconciliation() {
            if (!this.currentProposalId) return;
            this.reconciliationData = null;
            this.reconciliationLoading = true;
            this.showReconciliation = true;
            try {
                const url = `/api/proposal/${this.currentProposalId}/area_reconciliation/`;
                const csrfToken = helpers.getCookie('csrftoken');
                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                    body: JSON.stringify({
                        proposal_id: this.currentProposalId,
                    }),
                });
                const data = await response.json();
                if (!response.ok || !data.success) {
                    throw new Error(
                        data.error ||
                            data.message ||
                            'Failed to load reconciliation'
                    );
                }
                this.reconciliationData = data;
            } catch (error) {
                console.error('Error loading area reconciliation:', error);
                this.reconciliationData = { error: error.message };
            } finally {
                this.reconciliationLoading = false;
            }
        },

        async exportShapefileReport() {
            if (!this.currentProposalId) return;
            try {
                const url = `/api/proposal/${this.currentProposalId}/shapefile_report/`;
                const response = await fetch(url);
                if (!response.ok) {
                    let msg = 'Failed to export report';
                    try {
                        const data = await response.json();
                        msg = data.error || data.detail || msg;
                    } catch (e) {
                        // not JSON
                    }
                    throw new Error(msg);
                }
                const blob = await response.blob();
                const link = document.createElement('a');
                link.href = window.URL.createObjectURL(blob);
                link.download = `proposal_${this.currentProposalId}_shapefile_report.docx`;
                document.body.appendChild(link);
                link.click();
                link.remove();
                window.URL.revokeObjectURL(link.href);
            } catch (error) {
                console.error('Error exporting shapefile report:', error);
                await swal.fire({
                    icon: 'error',
                    title: 'Export Failed',
                    text: error.message || 'Failed to export report.',
                    confirmButtonText: 'OK',
                });
            }
        },

        formatReconcileArea(value) {
            if (value === null || value === undefined || value === '') {
                return '—';
            }
            const num = Number(value);
            return Number.isFinite(num) ? num.toFixed(4) : '—';
        },

        formatReconcileDiff(value) {
            if (value === null || value === undefined || value === '') {
                return '—';
            }
            const num = Number(value);
            return Number.isFinite(num) ? num.toFixed(6) : '—';
        },

        initializeMap() {
            if (this.mapInitialized) return;
            console.log('initializeMap called');
            this.mapInitialized = true;

            const layer1Source = new VectorSource();
            const layer2Source = new VectorSource();
            const layer3Source = new VectorSource();
            const layer4Source = new VectorSource();

            const layer1Style = new Style({
                fill: new Fill({ color: 'rgba(255, 0, 0, 0.3)' }),
                stroke: new Stroke({ color: 'rgba(255, 0, 0, 0.8)', width: 2 }),
            });

            const layer2Style = new Style({
                fill: new Fill({ color: 'rgba(0, 0, 255, 0.3)' }),
                stroke: new Stroke({ color: 'rgba(0, 0, 255, 0.8)', width: 2 }),
            });

            const layer3Style = new Style({
                fill: new Fill({ color: 'rgba(68, 68, 68, 0.3)' }),
                stroke: new Stroke({
                    color: 'rgba(68, 68, 68, 0.8)',
                    width: 2,
                }),
            });

            this.layer1 = new VectorLayer({
                source: layer1Source,
                style: layer1Style,
                visible: this.layer1Visible,
            });

            this.layer2 = new VectorLayer({
                source: layer2Source,
                style: layer2Style,
                visible: this.layer2Visible,
            });

            // Layer3 with style function that respects feature styles
            this.layer3 = new VectorLayer({
                source: layer3Source,
                style: function (feature) {
                    if (feature.getStyle && feature.getStyle()) {
                        return feature.getStyle();
                    }
                    return layer3Style;
                },
                visible: this.layer3Visible,
            });

            this.layer4 = new VectorLayer({
                source: layer4Source,
                style: this.layer4Style,
                visible: this.layer4Visible,
                zIndex: 10,
            });

            const baseLayer = new TileLayer({ source: new OSM() });

            this.map = new Map({
                target: this.$refs.mapContainer,
                layers: [
                    baseLayer,
                    this.layer1,
                    this.layer2,
                    this.layer3,
                    this.layer4,
                ],
                view: new View({
                    projection: 'EPSG:4326',
                    center: fromLonLat([121.5, -24.5], 'EPSG:4326'),
                    zoom: 6,
                }),
            });

            console.log(
                'Map created, interactions count:',
                this.map.getInteractions().getLength()
            );

            // Add global click listener for debugging
            this.globalClickHandler = (evt) => {
                console.log('Map click at', evt.coordinate);
            };
            this.map.on('click', this.globalClickHandler);

            this.setupSelectInteraction();

            if (this.featureCollection) {
                this.updateLayer1(this.featureCollection);
            }
            if (this.featureCollection2) {
                this.updateLayer2(this.featureCollection2);
            }
            if (this.featureCollection3) {
                this.updateLayer3(this.featureCollection3);
            }
            if (this.featureCollection4 && this.featureCollection4.length > 0) {
                this.updateLayer4(this.featureCollection4);
            }

            window.addEventListener('resize', this.handleResize);
            document.addEventListener('keydown', this.handleEscape);
        },

        setupSelectInteraction() {
            if (this.selectInteraction) {
                this.map.removeInteraction(this.selectInteraction);
            }

            this.selectInteraction = new Select({
                condition: singleClick,
                layers: [this.layer1, this.layer2, this.layer3, this.layer4],
                style: this.highlightStyle,
                multi: false,
            });

            this.selectInteraction.on('select', (event) => {
                console.log(
                    'Default select interaction fired, selected:',
                    event.selected.length
                );
                if (event.selected.length > 0) {
                    this.selectedFeature = event.selected[0];
                    this.showAdditionalInfo = false;
                } else {
                    this.selectedFeature = null;
                    this.showAdditionalInfo = false;
                }
            });

            this.map.addInteraction(this.selectInteraction);
            console.log(
                'Select interaction added, total interactions:',
                this.map.getInteractions().getLength()
            );
        },

        closeFeaturePopup() {
            this.selectedFeature = null;
            this.showAdditionalInfo = false;
            if (this.selectInteraction) {
                this.selectInteraction.getFeatures().clear();
            }
        },

        toggleMaximise() {
            this.isMaximised = !this.isMaximised;
            setTimeout(() => {
                this.map.updateSize();
            }, 100);
        },

        handleEscape(event) {
            if (event.key === 'Escape' && this.isMaximised) {
                this.isMaximised = false;
                setTimeout(() => {
                    this.map.updateSize();
                }, 100);
            }
        },

        handleResize() {
            if (this.map) {
                setTimeout(() => {
                    this.map.updateSize();
                }, 100);
            }
        },

        forceToRefreshMap: function () {
            console.log('forceToRefreshMap called');
            if (this.map) {
                // Update map size
                this.map.updateSize();

                // Force layer source updates
                if (this.layer1 && this.layer1.getSource()) {
                    this.layer1.getSource().changed();
                }
                if (this.layer2 && this.layer2.getSource()) {
                    this.layer2.getSource().changed();
                }
                if (this.layer3 && this.layer3.getSource()) {
                    this.layer3.getSource().changed();
                }
                if (this.layer4 && this.layer4.getSource()) {
                    this.layer4.getSource().changed();
                }

                // Force render
                this.map.render();

                // Re-zoom to fit if we have features
                this.zoomToActiveLayer();

                console.log('Map refresh completed');
            } else {
                console.warn('Map not initialized');
            }
        },

        // Add method to update layer1 externally
        updateLayer1: function (geoJSON) {
            console.log('External updateLayer1 called');
            if (!this.layer1 || !geoJSON) return;

            const format = new GeoJSON();
            const features = format.readFeatures(geoJSON, {
                featureProjection: 'EPSG:4326',
                dataProjection: 'EPSG:4326',
            });

            this.layer1.getSource().clear();
            this.layer1.getSource().addFeatures(features);
            this.layer1FeatureCount = features.length;
            console.log('Layer1 updated, features added:', features.length);

            // Make layer visible
            this.layer1.setVisible(true);
            this.layer1Visible = true;

            // Zoom to fit if needed
            if (features.length > 0 && !this.hasLayer2) {
                this.zoomToLayer('layer1');
            }
        },

        // Add method to update layer2 externally
        updateLayer2: function (geoJSON) {
            console.log('External updateLayer2 called');
            if (!this.layer2 || !geoJSON) return;

            this.hasLayer2 = true;
            this.layer2Visible = true;
            this.layer2.setVisible(true);

            const format = new GeoJSON();
            const features = format.readFeatures(geoJSON, {
                featureProjection: 'EPSG:4326',
                dataProjection: 'EPSG:4326',
            });

            this.layer2.getSource().clear();
            this.layer2.getSource().addFeatures(features);
            this.layer2FeatureCount = features.length;
            console.log('Layer2 updated, features added:', features.length);

            if (features.length > 0) {
                this.zoomToLayer('layer2');
            }
        },

        // Add method to update layer3 externally
        updateLayer3: function (geoJSON) {
            console.log('External updateLayer3 called');
            if (!this.layer3 || !geoJSON) return;

            this.hasLayer3 = true;
            this.layer3Visible = true;
            this.layer3.setVisible(true);

            const format = new GeoJSON();
            const features = format.readFeatures(geoJSON, {
                featureProjection: 'EPSG:4326',
                dataProjection: 'EPSG:4326',
            });

            this.layer3.getSource().clear();
            this.layer3.getSource().addFeatures(features);
            this.layer3FeatureCount = features.length;
            console.log('Layer3 updated, features added:', features.length);

            if (features.length > 0) {
                this.zoomToLayer('layer3');
            }
        },

        updateLayer4(geometryList) {
            if (!this.layer4) return;

            this.hasLayer4 = geometryList.length > 0;
            this.geometryCollections = geometryList;

            // Calculate total features across all geometry collections
            let totalFeatures = 0;
            geometryList.forEach((geo) => {
                if (geo && geo.features) {
                    totalFeatures += geo.features.length;
                }
            });
            this.layer4FeatureCount = totalFeatures;

            this.layer4.getSource().clear();

            if (this.layer4Visible && geometryList.length > 0) {
                if (
                    this.selectedGeometryIndex === null ||
                    this.selectedGeometryIndex >= geometryList.length
                ) {
                    this.selectedGeometryIndex = 0;
                }
                this.displayGeometryCollection(this.selectedGeometryIndex);
            } else if (geometryList.length === 0) {
                this.selectedGeometryIndex = null;
            }
        },

        toggleGeometryCollection(geometryIndex) {
            console.log('Selecting geometry index:', geometryIndex);
            this.selectedGeometryIndex = parseInt(geometryIndex);
            this.displayGeometryCollection(this.selectedGeometryIndex);
        },

        displayGeometryCollection(geometryIndex) {
            if (!this.layer4 || !this.geometryCollections[geometryIndex]) {
                console.log(
                    'Cannot display geometry - layer4:',
                    this.layer4,
                    'geometry at index:',
                    geometryIndex
                );
                return;
            }

            const format = new GeoJSON();
            const features = format.readFeatures(
                this.geometryCollections[geometryIndex],
                {
                    featureProjection: 'EPSG:4326',
                    dataProjection: 'EPSG:4326',
                }
            );

            this.layer4.getSource().clear();
            this.layer4.getSource().addFeatures(features);

            if (features.length > 0) {
                this.zoomToLayer('layer4');
            }
        },

        toggleLayer(layerName) {
            if (layerName === 'layer1') {
                this.layer1.setVisible(this.layer1Visible);
            } else if (layerName === 'layer2' && this.layer2) {
                this.layer2.setVisible(this.layer2Visible);
            } else if (layerName === 'layer3' && this.layer3) {
                this.layer3.setVisible(this.layer3Visible);
            } else if (layerName === 'layer4' && this.layer4) {
                this.layer4.setVisible(this.layer4Visible);
                if (this.layer4Visible && this.hasLayer4) {
                    if (
                        this.selectedGeometryIndex === null &&
                        this.geometryCollections.length > 0
                    ) {
                        this.selectedGeometryIndex = 0;
                    }
                    if (this.selectedGeometryIndex !== null) {
                        this.displayGeometryCollection(
                            this.selectedGeometryIndex
                        );
                    }
                }
            }
        },

        zoomToActiveLayer() {
            if (
                this.hasLayer4 &&
                this.layer4Visible &&
                this.selectedGeometryIndex !== null
            ) {
                this.zoomToLayer('layer4');
            } else if (this.hasLayer3 && this.layer3Visible) {
                this.zoomToLayer('layer3');
            } else if (this.hasLayer2 && this.layer2Visible) {
                this.zoomToLayer('layer2');
            } else if (this.layer1Visible) {
                this.zoomToLayer('layer1');
            }
        },

        zoomToLayer(layerName) {
            let layer;
            if (layerName === 'layer1') {
                layer = this.layer1;
            } else if (layerName === 'layer2') {
                layer = this.layer2;
            } else if (layerName === 'layer3') {
                layer = this.layer3;
            } else if (layerName === 'layer4') {
                layer = this.layer4;
            }

            if (!layer || !layer.getVisible()) return;

            const source = layer.getSource();
            const features = source.getFeatures();

            if (features.length > 0) {
                const extent = source.getExtent();
                this.map.getView().fit(extent, {
                    padding: [20, 20, 20, 20],
                    duration: 1000,
                });
            }
        },

        refreshFromResponse() {
            this.$emit('refresh-from-response');
        },

        testLayer4() {
            console.log('Testing Layer 4...');
            console.log('Layer4 visible:', this.layer4.getVisible());
            console.log(
                'Layer4 source features:',
                this.layer4.getSource().getFeatures().length
            );

            this.layer4.getSource().changed();
            this.map.render();
        },

        toggleDataTable() {
            this.showDataTable = !this.showDataTable;
        },

        ensureNumber(value) {
            if (value === null || value === undefined) return null;
            const num = Number(value);
            return isNaN(num) ? null : num;
        },

        onPolygonSelected(polygonId) {
            console.log('Polygon selected:', polygonId);
            this.selectedPolygonId = polygonId;
            this.closeFeaturePopup();
            this.highlightPolygonInLayers(polygonId);
        },

        onZoomToPolygon(polygonId) {
            console.log('Zoom to polygon:', polygonId);
            this.selectedPolygonId = polygonId;
            this.zoomToPolygonInLayers(polygonId);
        },

        highlightPolygonInLayers(polygonId) {
            if (!this.map || !polygonId) return;

            const layers = [this.layer1, this.layer2, this.layer3, this.layer4];

            for (const layer of layers) {
                if (!layer || !layer.getVisible()) continue;

                const source = layer.getSource();
                const features = source.getFeatures();

                const foundFeature = this.findFeatureById(features, polygonId);

                if (foundFeature) {
                    this.selectInteraction.getFeatures().clear();
                    this.selectInteraction.getFeatures().push(foundFeature);
                    this.selectedFeature = foundFeature;
                    this.showAdditionalInfo = false;
                    console.log(
                        'Found and highlighted polygon in layer:',
                        layer
                    );
                    return;
                }
            }

            console.warn(
                'Polygon with ID',
                polygonId,
                'not found in any visible layer'
            );
        },

        zoomToPolygonInLayers(polygonId) {
            if (!this.map || !polygonId) return;

            // Search layer3 first (processed layer — relates to datatable), then others
            const layers = [this.layer3, this.layer1, this.layer2, this.layer4];

            for (const layer of layers) {
                if (!layer || !layer.getVisible()) continue;

                const source = layer.getSource();
                const features = source.getFeatures();

                const foundFeature = this.findFeatureById(features, polygonId);

                if (foundFeature) {
                    this.selectInteraction.getFeatures().clear();
                    this.selectInteraction.getFeatures().push(foundFeature);
                    this.selectedFeature = foundFeature;
                    this.showAdditionalInfo = false;
                    this.zoomToFeature(foundFeature);
                    console.log('Found and zoomed to polygon in layer:', layer);
                    return;
                }
            }

            console.warn(
                'Polygon with ID',
                polygonId,
                'not found in any visible layer'
            );
        },

        findFeatureById(features, polygonId) {
            return features.find((feature) => {
                const featureId =
                    feature.get('poly_id_new') ||
                    feature.get('id') ||
                    feature.get('polygon_id') ||
                    feature.get('poly_id') ||
                    feature.get('name') ||
                    feature.get('fea_id') ||
                    (feature.get('properties') &&
                        (feature.get('properties').poly_id_new ||
                            feature.get('properties').id ||
                            feature.get('properties').polygon_id ||
                            feature.get('properties').poly_id ||
                            feature.get('properties').name ||
                            feature.get('properties').fea_id));

                return (
                    featureId && featureId.toString() === polygonId.toString()
                );
            });
        },

        zoomToFeature(feature) {
            if (!feature || !this.map) return;

            const geometry = feature.getGeometry();
            if (geometry) {
                const extent = geometry.getExtent();
                this.map.getView().fit(extent, {
                    padding: [50, 50, 50, 50],
                    duration: 1000,
                    maxZoom: 15,
                });
            }
        },

        // Handler for merge tool to update parent data
        handleProcessedGeometryUpdate(updatedGeoJSON) {
            this.ignoreNextPropUpdate = true; // prevent overwriting from prop
            this.$emit('update-processed-geometry', updatedGeoJSON);
        },

        // Update these methods in component_map.vue
        disableSelectInteraction() {
            console.log('Disabling select interaction');
            if (this.selectInteraction) {
                // First clear any selected features
                this.selectInteraction.getFeatures().clear();
                // Then remove the interaction
                this.map.removeInteraction(this.selectInteraction);
                this.selectInteraction = null;

                // Also clear the selected feature data
                this.selectedFeature = null;
                this.showAdditionalInfo = false;
            }
        },

        enableSelectInteraction() {
            console.log('Enabling select interaction');
            if (!this.selectInteraction) {
                this.setupSelectInteraction();
            }
        },

        // Add to methods in component_map.vue
        getJSONFeatures() {
            console.log('getJSONFeatures called');
            // Return the current feature collection from layer3 or whatever is needed
            if (this.layer3) {
                const features = this.layer3.getSource().getFeatures();
                return {
                    type: 'FeatureCollection',
                    features: features.map((f) =>
                        new GeoJSON().writeFeatureObject(f, {
                            featureProjection: 'EPSG:4326',
                            dataProjection: 'EPSG:4326',
                        })
                    ),
                };
            }
            return null;
        },

        // Add this method to safely extract feature values
        getFeatureValue(feature, key) {
            if (!feature) return 'N/A';

            // Check if the property exists directly on the feature
            let value = feature.get(key);

            // Check in properties object (common in GeoJSON)
            if (value === undefined || value === null) {
                const properties = feature.get('properties');
                if (properties && properties[key] !== undefined) {
                    value = properties[key];
                }
            }

            // Check for nested properties with different naming conventions
            if (value === undefined || value === null) {
                const alternativeKeys = [
                    key.toLowerCase(),
                    key.replace(/_/g, ''),
                    key.replace(/_/g, ' '),
                    key.toUpperCase(),
                ];

                const properties = feature.get('properties');

                for (const altKey of alternativeKeys) {
                    // Check direct
                    const directValue = feature.get(altKey);
                    if (directValue !== undefined && directValue !== null) {
                        value = directValue;
                        break;
                    }

                    // Check in properties
                    if (
                        properties &&
                        properties[altKey] !== undefined &&
                        properties[altKey] !== null
                    ) {
                        value = properties[altKey];
                        break;
                    }
                }
            }

            return this.formatFeatureValue(key, value);
        },

        formatFeatureValue(key, value) {
            if (value === undefined || value === null || value === '') {
                return 'N/A';
            }

            // Polygon ID is an identifier — render as a plain integer, not a float.
            if (key === 'polygon_id') {
                const n = parseInt(value, 10);
                return Number.isNaN(n) ? value : n;
            }

            // Date fields may be ISO strings or epoch millis (from pandas/gdf)
            if (
                typeof key === 'string' &&
                (key.includes('date') || key.endsWith('_on'))
            ) {
                const year = this.parseFeatureYear(value);
                if (year !== null) return year;
            }

            if (typeof value === 'number') {
                return value.toFixed(2);
            }

            return value;
        },

        parseFeatureYear(value) {
            try {
                const date = new Date(value);
                if (!isNaN(date.getTime())) {
                    const year = date.getFullYear().toString();
                    // Sentinel used for "no operation" dates.
                    return year === '9999' ? null : year;
                }
            } catch (e) {
                // fall through
            }
            return null;
        },

        // In component_map.vue, update the clearCutSelection method:
        clearCutSelection() {
            console.log('CLEAR CUT SELECTION CALLED - starting cleanup');
            // Clear the selected feature data
            this.selectedFeature = null;
            this.showAdditionalInfo = false;
            // Clear the select interaction
            if (this.selectInteraction) {
                console.log('Clearing select interaction features');
                this.selectInteraction.getFeatures().clear();
            } else {
                console.log('No select interaction found');
            }
            // Also clear any highlighted polygon from the polygon highlight layer
            if (this.polygonHighlightLayer) {
                console.log('Clearing polygon highlight layer');
                this.polygonHighlightLayer.getSource().clear();
            }
            // Force a re-render
            if (this.map) {
                console.log('Forcing map re-render');
                this.map.render();
            }
            console.log('CLEAR CUT SELECTION COMPLETED');
        },
    },
};
</script>

<style scoped>
.map-container {
    position: relative;
    width: 100%;
    height: 600px;
    min-height: 400px;
    transition: all 0.3s ease;
}

.map-container.maximised {
    position: fixed;
    top: 0;
    left: 0;
    width: 100vw;
    height: 100vh;
    z-index: 10000;
    background: white;
}

.map {
    width: 100%;
    height: 100%;
    position: absolute;
    top: 0;
    left: 0;
}

.map-controls {
    position: absolute;
    top: 10px;
    right: 10px;
    display: flex;
    flex-direction: column;
    gap: 5px;
    z-index: 1000;
}

.control-btn {
    background: white;
    border: 1px solid #ccc;
    border-radius: 4px;
    padding: 8px;
    cursor: pointer;
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
    display: flex;
    align-items: center;
    justify-content: center;
    color: #333;
    width: 36px;
    height: 36px;
    transition: all 0.2s ease;
}

.control-btn:hover {
    background: #f5f5f5;
    transform: scale(1.05);
}

.layer-control-popup {
    position: absolute;
    top: 50px;
    right: 50px;
    background: white;
    border: 1px solid #ccc;
    border-radius: 4px;
    padding: 12px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
    z-index: 1000;
    min-width: 280px;
    max-width: 400px;
}

/* Compact Feature Popup Styles (mirrors component_map2.vue) */
.feature-popup {
    position: absolute;
    top: 50px;
    right: 10px;
    background: white;
    border: 1px solid #ccc;
    border-radius: 4px;
    padding: 12px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
    z-index: 1000;
    min-width: 260px;
    max-width: 320px;
    /* max-height and overflow-y are now set dynamically */
}

.popup-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
    border-bottom: 1px solid #eee;
    padding-bottom: 6px;
}

.popup-header h3 {
    margin: 0;
    font-size: 13px;
    font-weight: 600;
}

.close-btn {
    background: none;
    border: none;
    font-size: 16px;
    cursor: pointer;
    color: #666;
    padding: 2px;
    line-height: 1;
}

.close-btn:hover {
    color: #333;
}

.layer-list {
    display: flex;
    flex-direction: column;
    gap: 6px;
}

.layer-item label {
    display: flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
    font-size: 13px;
    width: 100%;
}

.layer-item input[type='checkbox'] {
    margin: 0;
}

.layer-label {
    display: flex;
    align-items: center;
    justify-content: space-between;
    width: 100%;
}

.layer-label-text {
    display: inline-flex;
    align-items: center;
    gap: 6px;
}

.feature-count-badge {
    display: inline-block;
    background-color: #007bff;
    color: white;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 6px;
    border-radius: 10px;
    margin-left: 8px;
    min-width: 24px;
    text-align: center;
}

.nested-radio-group {
    margin-left: 16px;
    margin-top: 6px;
    padding-left: 8px;
    border-left: 2px solid #e0e0e0;
}

.radio-item {
    margin: 4px 0;
}

.radio-item label {
    display: flex;
    align-items: center;
    gap: 6px;
    cursor: pointer;
    font-size: 12px;
    color: #666;
}

.radio-item input[type='radio'] {
    margin: 0;
}

.feature-content {
    font-size: 12px;
}

.feature-table.basic-attributes {
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 10px;
}

.feature-table.basic-attributes th,
.feature-table.basic-attributes td {
    padding: 3px 6px;
    text-align: left;
    border-bottom: 1px solid #f0f0f0;
    line-height: 1.2;
}

.feature-table.basic-attributes th {
    font-weight: 600;
    color: #555;
    white-space: nowrap;
    padding-right: 10px;
    width: 40%;
    font-size: 11px;
}

.feature-table.basic-attributes td {
    color: #333;
    word-break: break-word;
    font-size: 11px;
}

.feature-table.basic-attributes tr:last-child th,
.feature-table.basic-attributes tr:last-child td {
    border-bottom: none;
}

.info-toggle-section {
    margin: 10px 0;
    padding: 8px 0;
    border-top: 1px solid #eee;
    border-bottom: 1px solid #eee;
}

.info-toggle-btn {
    display: flex;
    align-items: center;
    gap: 6px;
    background: none;
    border: none;
    color: #007bff;
    cursor: pointer;
    padding: 3px 6px;
    border-radius: 3px;
    transition: all 0.2s;
    font-size: 11px;
    width: 100%;
    justify-content: center;
}

.info-toggle-btn:hover {
    background-color: #f8f9fa;
}

.toggle-text {
    font-weight: 500;
}

.additional-attributes {
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px solid #eee;
}

/* Custom scrollbar for the popup */
.feature-popup::-webkit-scrollbar {
    width: 6px;
}

.feature-popup::-webkit-scrollbar-track {
    background: #f1f1f1;
    border-radius: 3px;
}

.feature-popup::-webkit-scrollbar-thumb {
    background: #c1c1c1;
    border-radius: 3px;
}

.feature-popup::-webkit-scrollbar-thumb:hover {
    background: #a8a8a8;
}

.geometry-item-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    width: 100%;
}

.cht-link-btn {
    background: none;
    border: none;
    cursor: pointer;
    font-size: 13px;
    padding: 2px 6px;
    border-radius: 3px;
    transition: background-color 0.2s;
}

.cht-link-btn:hover {
    background-color: #f0f0f0;
}

.cht-dialog-overlay {
    position: fixed;
    top: 0;
    left: 0;
    width: 100vw;
    height: 100vh;
    background: rgba(0, 0, 0, 0.5);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 10001;
}

.cht-dialog {
    background: white;
    border-radius: 8px;
    padding: 16px;
    max-width: 90vw;
    max-height: 90vh;
    width: 950px;
    overflow: auto;
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
}

.cht-content {
    max-height: 70vh;
    overflow-y: auto;
}

.cht-table-section {
    margin-bottom: 20px;
}

.cht-table-section h4 {
    margin: 0 0 10px 0;
    color: #333;
    font-size: 15px;
    border-bottom: 2px solid #007bff;
    padding-bottom: 4px;
}

.table-container {
    overflow-x: auto;
    border: 1px solid #ddd;
    border-radius: 4px;
}

.cht-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 11px;
}

.cht-table th,
.cht-table td {
    padding: 6px 8px;
    text-align: left;
    border-bottom: 1px solid #eee;
    border-right: 1px solid #eee;
    white-space: nowrap;
}

.cht-table th {
    background-color: #f8f9fa;
    font-weight: 600;
    color: #495057;
    position: sticky;
    top: 0;
}

.cht-table tr:hover {
    background-color: #f5f5f5;
}

.cht-table th:last-child,
.cht-table td:last-child {
    border-right: none;
}

.reconcile-dialog {
    width: 1100px;
}

.reconcile-summary {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 12px;
}

.reconcile-summary .badge {
    font-size: 12px;
    padding: 6px 10px;
}

.reconcile-loading,
.reconcile-error {
    padding: 24px;
    text-align: center;
    color: #666;
}

.reconcile-error {
    color: #dc3545;
}

.reconcile-subhead {
    margin: 16px 0 8px 0;
    color: #333;
    font-size: 14px;
    border-bottom: 2px solid #007bff;
    padding-bottom: 4px;
}

.help-tip {
    position: relative;
    display: inline-flex;
    align-items: center;
    color: #6c757d;
    cursor: help;
    font-size: 0.85em;
    margin-left: 6px;
}

.help-tip::after {
    content: attr(data-tip);
    position: absolute;
    top: calc(100% + 6px);
    left: 0;
    background: rgba(33, 37, 41, 0.95);
    color: #fff;
    padding: 7px 10px;
    border-radius: 4px;
    font-size: 12px;
    font-weight: normal;
    line-height: 1.45;
    white-space: normal;
    width: max-content;
    max-width: 560px;
    z-index: 11000;
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.15s ease;
    text-align: left;
}

.help-tip:hover::after {
    opacity: 1;
}

.reconcile-total-row td {
    font-weight: 700;
    background-color: #f1f3f5;
    border-top: 2px solid #495057;
}

.reconcile-icon-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    background: transparent;
    border: none;
    color: #007bff;
    font-size: 13px;
    padding: 0;
    cursor: pointer;
    line-height: 1;
}

.reconcile-icon-btn:hover {
    color: #0056b3;
}

/* Floating merge panel styles are now in the child component */

:deep(.swal2-container) {
    z-index: 10003 !important;
}

:deep(.swal2-popup) {
    z-index: 10004 !important;
}

:deep(.swal2-backdrop-show) {
    z-index: 10003 !important;
}
</style>

<style>
/* Global styles for SweetAlert2 in this component context */
.swal2-popup-custom {
    z-index: 10004 !important;
}

.swal2-container {
    z-index: 10003 !important;
}
</style>
