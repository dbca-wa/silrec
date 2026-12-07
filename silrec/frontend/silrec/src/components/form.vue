<template lang="html">
    <div class="">
        <div v-if="$route.query.debug?.toLowerCase() === 'true'">
            src/components/form.vue
        </div>
        <div v-if="proposal" id="scrollspy-heading" class=""></div>

        <!-- Shapefile Upload Section -->
        <FormSection
            :form-collapse="false"
            label="Shapefile Upload"
            index="shapefile_upload"
        >
            <div class="shapefile-upload-container">
                <!-- Filename display when shapefile actions hidden (read-only, no delete) -->
                <div
                    v-if="fileNameToDisplay && !showShapefileActions"
                    class="uploaded-filename d-flex align-items-center"
                >
                    <i class="bi bi-file-earmark-zip me-1"></i>
                    <span class="text-muted">Uploaded:</span>
                    <strong
                        class="ms-1 text-truncate"
                        style="max-width: 300px"
                        :title="fileNameToDisplay"
                    >
                        {{ truncatedFileName }}
                    </strong>
                    <a
                        :href="api_endpoints.download_shapefile(proposalId)"
                        class="btn btn-sm btn-link text-info ms-2 p-0"
                        title="Download Shapefile"
                    >
                        <i class="bi bi-download"></i>
                    </a>
                </div>

                <div v-if="showShapefileActions" class="upload-controls">
                    <div class="d-flex align-items-center flex-wrap">
                        <button
                            :class="[
                                'btn',
                                shapefileDisabled
                                    ? 'btn-secondary'
                                    : 'btn-primary',
                                'me-2',
                            ]"
                            @click="triggerShapefileUpload"
                            :disabled="uploadingShapefile || shapefileDisabled"
                        >
                            <i class="bi bi-upload me-2"></i>
                            Upload Shapefile
                        </button>

                        <!-- Display uploaded filename with delete button (inline right of Upload button) -->
                        <div
                            v-if="fileNameToDisplay"
                            class="uploaded-filename d-flex align-items-center"
                        >
                            <i class="bi bi-file-earmark-zip me-1"></i>
                            <span class="text-muted">Uploaded:</span>
                            <strong
                                class="ms-1 text-truncate"
                                style="max-width: 300px"
                                :title="fileNameToDisplay"
                            >
                                {{ truncatedFileName }}
                            </strong>

                            <!-- Download button -->
                            <a
                                :href="
                                    api_endpoints.download_shapefile(proposalId)
                                "
                                class="btn btn-sm btn-link text-info ms-2 p-0"
                                title="Download Shapefile"
                            >
                                <i class="bi bi-download"></i>
                            </a>

                            <!-- Delete button -->
                            <button
                                class="btn btn-sm btn-link text-danger ms-2 p-0"
                                @click="confirmDeleteShapefile"
                                :disabled="
                                    uploadingShapefile ||
                                    !hasShapefile ||
                                    shapefileDisabled
                                "
                            >
                                <i class="bi bi-trash"></i>
                            </button>
                        </div>

                        <!-- Lock banner when another proposal is processing -->
                        <div
                            v-if="isLocked"
                            class="alert alert-warning py-2 px-3 mb-2 ms-auto d-flex align-items-center gap-2"
                            style="font-size: 0.9em; width: fit-content"
                        >
                            <i class="bi bi-lock-fill"></i>
                            <span>
                                Shapefile Processing Not Permitted — locked by
                                proposal
                                <strong>{{ lockedByLodgement }}</strong>
                            </span>
                        </div>

                        <!-- Shapefile action buttons -->
                        <div class="ms-auto d-flex gap-2">
                            <button
                                class="btn revert-btn"
                                :class="revertBtnClass"
                                @click="openRevertDialog"
                                :disabled="revertBtnDisabled"
                                :title="revertBtnTitle"
                                style="min-width: 100px"
                            >
                                <i
                                    class="bi bi-arrow-counterclockwise me-2"
                                ></i>
                                <span v-if="revertingShapefile">
                                    <span
                                        class="spinner-border spinner-border-sm me-2"
                                        role="status"
                                        aria-hidden="true"
                                    ></span>
                                    Reverting...
                                </span>
                                <span v-else>Revert</span>
                            </button>

                            <button
                                class="btn keep-btn"
                                :class="keepBtnClass"
                                @click="openKeepDialog"
                                :disabled="keepBtnDisabled"
                                :title="keepBtnTitle"
                                style="min-width: 100px"
                            >
                                <i class="bi bi-check-lg me-2"></i>
                                <span v-if="keepingShapefile">
                                    <span
                                        class="spinner-border spinner-border-sm me-2"
                                        role="status"
                                        aria-hidden="true"
                                    ></span>
                                    Keeping...
                                </span>
                                <span v-else>Keep</span>
                            </button>

                            <button
                                class="btn process-btn"
                                :class="processBtnClass"
                                @click="openProcessDialog"
                                :disabled="processBtnDisabled"
                                :title="processBtnTitle"
                                style="min-width: 100px"
                            >
                                <i class="bi bi-gear me-2"></i>
                                <span v-if="processingShapefile">
                                    <span
                                        class="spinner-border spinner-border-sm me-2"
                                        role="status"
                                        aria-hidden="true"
                                    ></span>
                                    Processing...
                                </span>
                                <span v-else>Process Shapefile</span>
                            </button>

                            <button
                                v-if="showSliverReviewIcon"
                                class="btn btn-outline-info view-review-btn"
                                @click="openSliverReviewReadOnly"
                                title="View sliver merge details (read-only)"
                            >
                                <i class="bi bi-eye"></i>
                            </button>
                        </div>
                    </div>

                    <!-- Hidden file input for shapefile upload -->
                    <input
                        type="file"
                        ref="shapefileInput"
                        accept=".zip,.shz,.gpkg,.shp,.shx,.dbf,.prj"
                        :multiple="true"
                        style="display: none"
                        @change="handleShapefileUpload"
                    />

                    <!-- Upload Progress -->
                    <div v-if="uploadingShapefile" class="upload-progress mt-2">
                        <div class="progress">
                            <div
                                class="progress-bar progress-bar-striped progress-bar-animated"
                                role="progressbar"
                                :style="{ width: uploadProgress + '%' }"
                            >
                                {{ uploadProgress }}%
                            </div>
                        </div>
                        <small class="text-muted">{{ uploadStatus }}</small>
                    </div>

                    <!-- Upload Error -->
                    <div v-if="uploadError" class="alert alert-danger mt-2">
                        {{ uploadError }}
                    </div>

                    <!-- Success Message -->
                    <div v-if="uploadSuccess" class="alert alert-success mt-2">
                        <i class="bi bi-check-circle me-2"></i>
                        Shapefile uploaded and processed successfully!
                    </div>

                    <!-- Processing Error -->
                    <div v-if="processError" class="alert alert-danger mt-2">
                        {{ processError }}
                    </div>
                </div>

                <div v-if="showShapefileActions" class="upload-info mt-2">
                    <small class="text-muted">
                        <i class="bi bi-info-circle me-1"></i>
                        Upload either:
                        <ul class="mt-1 mb-0 ps-3">
                            <li>
                                A single <strong>.zip</strong> or
                                <strong>.shz</strong> file containing all
                                shapefile components
                            </li>
                            <li>
                                A single <strong>.gpkg</strong> (GeoPackage)
                                file
                            </li>
                            <li>
                                OR select multiple files:
                                <strong>.shp, .shx, .dbf, .prj</strong> (select
                                all at once)
                            </li>
                        </ul>
                    </small>
                </div>
            </div>
        </FormSection>

        <!-- Map Component -->
        <FormSection
            :form-collapse="false"
            label="Map"
            index="proposal_geometry"
        >
            <slot name="slot_map_assessment_comments"></slot>
            <MapComponent
                ref="component_map"
                :key="componentMapKey"
                :context="proposal"
                :proposal-ids="[-1]"
                :featureCollection="geometriesToFeatureCollection"
                :featureCollection2="geometriesToFeatureCollection2"
                :featureCollection3="geometriesToFeatureCollection3"
                :featureCollection4="geometriesToFeatureCollection4"
                :displayFieldsConfig="displayFieldsConfig"
                :additionalFieldsConfig="additionalFieldsConfig"
                @update-processed-geometry="handleProcessedGeometryUpdate"
                @refresh-datatable="refreshPolygonCohortTable"
                style-by="operator"
                :filterable="false"
                :drawable="is_internal || !leaseLicence"
                :editable="true"
                :navbar-buttons-disabled="navbarButtonsDisabled"
                :saving-features="savingInProgress"
                level="internal"
                :polygon-cohort-readonly="
                    isReadOnlyUser ||
                    (proposal &&
                        (proposal.processing_status === 'review_completed' ||
                            proposal.processing_status === 'with_reviewer'))
                "
                :processing-status="
                    proposal ? proposal.processing_status : null
                "
                :map-info-text="
                    is_internal
                        ? ''
                        : leaseLicence
                          ? 'You cannot change the area anymore at this stage.</br>Display layers to check attributes of polygons with the <b>info</b> tool.</br>You can <b>save</b> the proposal and continue at a later time.'
                          : 'Use the <b>draw</b> tool to draw the area of the proposal you are interested in on the map.</br>Display layers to check attributes of polygons with the <b>info</b> tool.</br>You can <b>save</b> the proposal and continue at a later time.'
                "
                @validate-feature="validateFeature.bind(this)()"
                @refresh-from-response="refreshFromResponse"
                @finished-drawing="$emit('finished-drawing')"
                @deleted-features="$emit('deleted-features')"
            />
        </FormSection>

        <!-- Sliver Merge Review overlay (two-stage shapefile processing) -->
        <div
            v-if="showSliverReview || showSliverReviewReadOnly"
            class="sliver-review-overlay"
        >
            <div
                class="sliver-review-overlay-backdrop"
                @click="onSliverBackdropClick"
            ></div>
            <div class="sliver-review-overlay-content">
                <SliverMergeReview
                    ref="sliverReview"
                    v-if="showSliverReview && sliverReviewData"
                    :prompted="sliverReviewData.prompted"
                    :auto-mergeable="sliverReviewData.auto_mergeable"
                    :auto-merge-count="sliverReviewData.auto_merge_slivers"
                    :remembered-skipped="sliverReviewData.remembered_skipped"
                    :contexts="sliverReviewData.contexts"
                    @complete="onSliverDecisionComplete"
                    @cancel="cancelSliverReview"
                    @save="onSliverSave"
                />
                <SliverMergeReview
                    ref="sliverReviewReadOnly"
                    v-else-if="
                        showSliverReviewReadOnly && sliverReviewReadOnlyData
                    "
                    :prompted="sliverReviewReadOnlyData.prompted"
                    :auto-mergeable="sliverReviewReadOnlyData.auto_mergeable"
                    :contexts="sliverReviewReadOnlyData.contexts"
                    :processed-iters="sliverReviewReadOnlyData.processed_iters"
                    :read-only="true"
                    @cancel="cancelSliverReviewReadOnly"
                />
            </div>
        </div>
    </div>
</template>

<script>
import FormSection from '@/components/forms/section_toggle.vue';
import MapComponent from '@/components/common/component_map.vue';
import SliverMergeReview from '@/components/internal/sliver_merge_review.vue';
import { v4 as uuid } from 'uuid';
import Swal from 'sweetalert2';
import moment from 'moment';

import { api_endpoints, helpers } from '@/utils/hooks';
import permissionsMixin from '@/mixins/permissions';
//import {
//    owsQuery,
//    validateFeature,
//} from '@/components/common/map_functions.js';

export default {
    name: 'ProposalForm',
    mixins: [permissionsMixin],
    components: {
        FormSection,
        MapComponent,
        SliverMergeReview,
    },
    props: {
        proposal: {
            type: Object,
            required: true,
        },
        show_application_title: {
            type: Boolean,
            default: true,
        },
        submitterId: {
            type: Number,
            default: null,
        },
        canEditActivities: {
            type: Boolean,
            default: true,
        },
        is_external: {
            type: Boolean,
            default: false,
        },
        is_internal: {
            type: Boolean,
            default: false,
        },
        can_assess: {
            type: Boolean,
            default: false,
        },
        is_referee: {
            type: Boolean,
            default: false,
        },
        hasReferralMode: {
            type: Boolean,
            default: false,
        },
        hasOperatorMode: {
            type: Boolean,
            default: false,
        },
        referral: {
            type: Object,
            required: false,
            default: null,
        },
        readonly: {
            type: Boolean,
            default: true,
        },
        registrationOfInterest: {
            type: Boolean,
            default: true,
        },
        leaseLicence: {
            type: Boolean,
            default: true,
        },
        navbarButtonsDisabled: {
            type: Boolean,
            default: false,
        },
        savingInProgress: {
            type: Boolean,
            default: false,
        },
    },
    emits: [
        'refreshFromResponse',
        'formMounted',
        'update:GisData',
        'finished-drawing',
        'deleted-features',
    ],
    data: function () {
        return {
            can_modify: true,
            show_col_status_when_submitted: true,

            values: null,
            profile: {},
            uuid: null,
            keep_current_vessel: true,
            showPaymentTab: false,
            detailsText: null,
            defaultLocality: {
                id: null,
                proposal_id: this.proposal.id,
                district: null,
                lga: '',
            },
            districts: null,
            lgas: null,
            groups: [],
            api_endpoints: api_endpoints,

            loadingGroups: false,
            //owsQuery: owsQuery,
            //validateFeature: validateFeature,
            displayFieldsConfig: [
                { key: 'Block', label: 'Block' },
                { key: 'Compno', label: 'Comp No' },
                { key: 'fea_id', label: 'FEA ID' },
                { key: 'Area', label: 'Area (ha)' },
                { key: 'obj_code', label: 'Objective Code' },
                { key: 'species', label: 'Species' },
                { key: 'target_ba_m2ha', label: 'Target BA (m²/ha)' },
                { key: 'resid_ba_m2ha', label: 'Residual BA (m²/ha)' },
            ],
            additionalFieldsConfig: [
                { key: 'Region', label: 'Region' },
                { key: 'district', label: 'District' },
                { key: 'op_date', label: 'Operation Date (year)' },
                { key: 'regen_date', label: 'Regeneration Date (year)' },
                { key: 'resid_spha', label: 'Residual SPHA' },
                { key: 'target_spha', label: 'Target SPHA' },
            ],

            // Shapefile upload states
            uploadingShapefile: false,
            uploadProgress: 0,
            uploadStatus: '',
            uploadError: null,
            uploadSuccess: false,

            // Shapefile processing states
            processingShapefile: false,
            processError: null,

            // Sliver merge review (two-stage shapefile processing)
            showSliverReview: false,
            sliverReviewData: null,
            pendingThreshold: null,

            // Read-only post-processing sliver review
            showSliverReviewReadOnly: false,
            sliverReviewReadOnlyData: null,

            // Temporary filename for immediate feedback (until proposal updates)
            selectedFileName: '',
            originalShpBasename: '',

            // Map key – used only if we must force a full remount (rare)
            componentMapKey: 0,

            // Current user ID
            currentUserId: null,

            // Revert states
            revertingShapefile: false,
            revertError: null,

            // Keep states
            keepingShapefile: false,

            // Pending upload for confirmation flow
            pendingUpload: null,

            // to force map re-render
            componentMapKey: 0,

            // Whether a pg_dump file exists for this proposal on the server
            dumpFileExists: false,

            // Workflow options from API
            workflowOptions: null,
            workflowOptionsLoaded: false,
        };
    },
    computed: {
        proposalId: function () {
            return this.proposal ? this.proposal.id : null;
        },
        // Computed property for the stored filename from proposal
        storedFileName: function () {
            return this.proposal ? this.proposal.shapefile_name : null;
        },
        // Display filename: show selectedFileName during upload, otherwise storedFileName
        fileNameToDisplay: function () {
            return this.selectedFileName || this.storedFileName;
        },
        truncatedFileName: function () {
            var name = this.fileNameToDisplay;
            if (!name) return '';
            return name.length > 40 ? name.substring(0, 37) + '...' : name;
        },
        // Check if shapefile exists
        hasShapefile: function () {
            return !!(this.storedFileName || this.proposal.shapefile_json);
        },
        geometriesToFeatureCollection: function () {
            let vm = this;
            let featureCollection = {
                type: 'FeatureCollection',
                features: [],
            };

            if (vm.proposal && vm.proposal.shapefile_json) {
                // If shapefile_json exists, use it directly
                if (vm.proposal.shapefile_json.type === 'FeatureCollection') {
                    // Log for debugging
                    console.log(
                        'Returning shapefile_json with',
                        vm.proposal.shapefile_json.features?.length,
                        'features'
                    );
                    return vm.proposal.shapefile_json;
                }
            }

            // Fallback to existing logic
            let proposalgeometries = {
                ...(vm.proposal.proposalgeometry
                    ? vm.proposal.proposalgeometry
                    : {}),
            };

            if (Object.keys(proposalgeometries).length !== 0) {
                for (let feature of proposalgeometries['features']) {
                    feature['properties']['source'] = 'Proposal';
                    let model = {
                        id: vm.proposal.id,
                        details_url: vm.proposal.details_url,
                        application_type_name_display:
                            vm.proposal.application_type.name_display,
                        lodgement_number: vm.proposal.lodgement_number,
                        lodgement_date_display: moment(
                            vm.proposal.lodgement_date
                        ).format('DD/MM/YYYY'),
                        processing_status_display:
                            vm.proposal.processing_status,
                    };

                    feature['model'] = model;
                    featureCollection['features'].push(feature);
                }
            }
            return featureCollection;
        },

        // to force map refresh when key changes
        mapKey: function () {
            // Combine relevant data that should trigger a map refresh
            return JSON.stringify({
                shapefile: this.proposal?.shapefile_json,
                processed: this.proposal?.proposalgeometry_processed,
                hist: this.proposal?.proposalgeometry_hist,
            });
        },

        geometriesToFeatureCollection2: function () {
            let vm = this;
            let featureCollection = {
                type: 'FeatureCollection',
                features: [],
            };

            let proposalgeometries = {
                ...(vm.proposal.proposalgeometry_hist
                    ? vm.proposal.proposalgeometry_hist
                    : {}),
            };

            if (Object.keys(proposalgeometries).length !== 0) {
                for (let feature of proposalgeometries['features']) {
                    feature['properties']['source'] = 'Proposal';
                    let model = {
                        id: vm.proposal.id,
                        details_url: vm.proposal.details_url,
                        application_type_name_display:
                            vm.proposal.application_type.name_display,
                        lodgement_number: vm.proposal.lodgement_number,
                        lodgement_date_display: moment(
                            vm.proposal.lodgement_date
                        ).format('DD/MM/YYYY'),
                        processing_status_display:
                            vm.proposal.processing_status,
                    };

                    feature['model'] = model;
                    featureCollection['features'].push(feature);
                }
            }
            return featureCollection;
        },
        geometriesToFeatureCollection3: function () {
            let vm = this;
            let featureCollection = {
                type: 'FeatureCollection',
                features: [],
            };

            // Use processed geometries if available
            if (vm.proposal && vm.proposal.proposalgeometry_processed) {
                if (
                    vm.proposal.proposalgeometry_processed.type ===
                    'FeatureCollection'
                ) {
                    return vm.proposal.proposalgeometry_processed;
                }
            }

            let proposalgeometries = {
                ...(vm.proposal.proposalgeometry_processed
                    ? vm.proposal.proposalgeometry_processed
                    : {}),
            };

            if (Object.keys(proposalgeometries).length !== 0) {
                for (let feature of proposalgeometries['features']) {
                    feature['properties']['source'] = 'Proposal';
                    let model = {
                        id: vm.proposal.id,
                        details_url: vm.proposal.details_url,
                        application_type_name_display:
                            vm.proposal.application_type.name_display,
                        lodgement_number: vm.proposal.lodgement_number,
                        lodgement_date_display: moment(
                            vm.proposal.lodgement_date
                        ).format('DD/MM/YYYY'),
                        processing_status_display:
                            vm.proposal.processing_status,
                    };

                    feature['model'] = model;
                    featureCollection['features'].push(feature);
                }
            }
            return featureCollection;
        },
        geometriesToFeatureCollection4: function () {
            let vm = this;
            let proposalgeometries = {
                ...(vm.proposal.proposalgeometry_processed_iters
                    ? vm.proposal.proposalgeometry_processed_iters
                    : {}),
            };

            const resultList = [];
            for (const key in proposalgeometries) {
                let featureCollection = {
                    type: 'FeatureCollection',
                    features: [],
                    cht_init: Object,
                    cht_new: Object,
                };

                if (Object.keys(proposalgeometries[key]).length !== 0) {
                    for (let feature of proposalgeometries[key]['features']) {
                        feature['properties']['source'] = 'Proposal';
                        let model = {
                            id: vm.proposal.id,
                            details_url: vm.proposal.details_url,
                            application_type_name_display:
                                vm.proposal.application_type.name_display,
                            lodgement_number: vm.proposal.lodgement_number,
                            lodgement_date_display: moment(
                                vm.proposal.lodgement_date
                            ).format('DD/MM/YYYY'),
                            processing_status_display:
                                vm.proposal.processing_status,
                        };

                        feature['model'] = model;
                        featureCollection['features'].push(feature);
                    }
                    featureCollection['cht_init'] =
                        proposalgeometries[key]['cht_init'];
                    featureCollection['cht_new'] =
                        proposalgeometries[key]['cht_new'];
                }

                resultList.push(featureCollection);
            }

            return resultList;
        },

        // Check if there's processed data to revert
        hasProcessedData: function () {
            return !!(
                this.proposal &&
                (this.proposal.proposalgeometry_processed ||
                    this.proposal.proposalgeometry_processed_iters ||
                    this.proposal.geojson_data_processed ||
                    this.proposal.geojson_data_processed_iters)
            );
        },
        hasDumpFile: function () {
            return this.dumpFileExists;
        },
        // Only show shapefile actions in draft or processing_shapefile status
        showShapefileActions: function () {
            if (this.isReadOnlyUser) return false;
            if (
                this.isReviewerUser &&
                !this.isOperatorUser &&
                !this.isSilrecAdmin
            )
                return false;
            if (!this.workflowOptions || !this.workflowOptions.current_status)
                return false;
            const s = this.workflowOptions.current_status;
            return s === 'draft' || s === 'processing_shapefile';
        },
        shapefileDisabled: function () {
            if (this.isReadOnlyUser) return true;
            if (!this.isOperatorUser && !this.isSilrecAdmin) return true;
            if (!this.workflowOptions || !this.workflowOptions.current_status)
                return true;
            return (
                this.workflowOptions.current_status === 'processing_shapefile'
            );
        },

        // Button state computed properties from workflowOptions API
        wf: function () {
            return this.workflowOptions && this.workflowOptions.actions
                ? this.workflowOptions.actions
                : {};
        },
        isLocked: function () {
            return (
                this.workflowOptions && this.workflowOptions.is_locked === true
            );
        },
        lockedByLodgement: function () {
            return this.workflowOptions
                ? this.workflowOptions.locked_by_lodgement
                : null;
        },
        processBtnEnabled: function () {
            return (
                this.wf.process_shapefile && this.wf.process_shapefile.enabled
            );
        },
        processBtnDisabled: function () {
            return !this.processBtnEnabled || this.processingShapefile;
        },
        showSliverReviewIcon: function () {
            // Show the read-only review icon once processing has completed
            // (the Process Shapefile button is no longer enabled).
            return !this.processBtnEnabled && this.hasShapefile;
        },
        processBtnClass: function () {
            return this.processBtnEnabled ? 'btn-success' : 'btn-secondary';
        },
        processBtnTitle: function () {
            if (this.processingShapefile) return '';
            return this.wf.process_shapefile
                ? this.wf.process_shapefile.reason
                : '';
        },
        revertBtnEnabled: function () {
            return this.wf.revert && this.wf.revert.enabled;
        },
        revertBtnDisabled: function () {
            return !this.revertBtnEnabled || this.revertingShapefile;
        },
        revertBtnClass: function () {
            return this.revertBtnEnabled ? 'btn-warning' : 'btn-secondary';
        },
        revertBtnTitle: function () {
            if (this.revertingShapefile) return '';
            return this.wf.revert ? this.wf.revert.reason : '';
        },
        keepBtnEnabled: function () {
            return this.wf.keep && this.wf.keep.enabled;
        },
        keepBtnDisabled: function () {
            return !this.keepBtnEnabled || this.keepingShapefile;
        },
        keepBtnClass: function () {
            return this.keepBtnEnabled ? 'btn-primary' : 'btn-secondary';
        },
        keepBtnTitle: function () {
            if (this.keepingShapefile) return '';
            return this.wf.keep ? this.wf.keep.reason : '';
        },
    },
    created: function () {
        this.uuid = uuid();

        // Get current user ID
        this.getCurrentUser();
        this.fetchCurrentUser();
    },
    mounted: function () {
        this.$emit('formMounted');
        this.checkDumpFileExists();
        this.fetchWorkflowOptions();
    },
    watch: {
        proposal: {
            handler: function () {
                this.fetchWorkflowOptions();
            },
            deep: true,
        },
    },
    beforeUnmount: function () {
        // Cleanup if needed
    },
    methods: {
        handleProcessedGeometryUpdate(updatedGeoJSON) {
            // Update the proposal's processed geometry data
            // this.proposal.proposalgeometry_processed = updatedGeoJSON;
            // this.$emit('refreshFromResponse', this.proposal);
        },

        refreshFromResponse: function (data) {
            this.$emit('refreshFromResponse', data);
        },

        // Get current user
        getCurrentUser: async function () {
            try {
                // Try the correct user endpoint
                const response = await fetch('/api/users/current/');
                if (!response.ok) {
                    throw new Error('Failed to fetch user');
                }
                const data = await response.json();
                this.currentUserId = data.id;
            } catch (error) {
                console.error('Error getting current user:', error);

                // Fallback: try to get from the proposal submitter
                if (this.proposal && this.proposal.submitter_obj) {
                    this.currentUserId = this.proposal.submitter_obj.id;
                    console.log(
                        'Using submitter from proposal:',
                        this.currentUserId
                    );
                } else {
                    // Try to get from localStorage or session if available
                    const userStr = localStorage.getItem('user');
                    if (userStr) {
                        try {
                            const user = JSON.parse(userStr);
                            this.currentUserId = user.id;
                        } catch (e) {
                            console.error(
                                'Error parsing user from localStorage:',
                                e
                            );
                        }
                    }
                }
            }
        },

        // Shapefile Upload Methods
        triggerShapefileUpload: function () {
            this.$refs.shapefileInput.click();
        },

        handleShapefileUpload: function (event) {
            const files = event.target.files;
            if (!files || files.length === 0) {
                return;
            }

            // Store files for potential confirmation flow
            this.pendingUpload = files;

            // Check if there's an existing shapefile
            if (this.hasShapefile) {
                this.showReplaceConfirmation();
            } else {
                this.processUploadedFiles();
            }
        },

        showReplaceConfirmation: function () {
            Swal.fire({
                title: 'Replace Existing Shapefile?',
                html: `
                    <div style="text-align: left;">
                        <p>Uploading a new shapefile will:</p>
                        <ul style="margin-top: 5px;">
                            <li>Delete the current shapefile: <strong>${this.fileNameToDisplay || 'Unknown'}</strong></li>
                            <li>Clear all processed geometry data</li>
                            <li>Remove any generated polygons and cohorts</li>
                        </ul>
                        <p style="font-weight: bold; color: #dc3545; margin-top: 15px;">This action cannot be undone!</p>
                    </div>
                `,
                icon: 'warning',
                showCancelButton: true,
                confirmButtonText: 'Yes, Replace',
                cancelButtonText: 'Cancel',
                confirmButtonColor: '#dc3545',
                cancelButtonColor: '#6c757d',
            }).then((result) => {
                if (result.isConfirmed) {
                    this.processUploadedFiles(true);
                } else {
                    this.clearFileInput();
                    this.pendingUpload = null;
                }
            });
        },

        processUploadedFiles: async function (confirmed = false) {
            const files = this.pendingUpload;
            if (!files) return;

            // Reset previous upload state
            this.uploadSuccess = false;
            this.uploadError = null;
            this.processError = null;

            // Case 1: Single archive file (.zip, .shz) or GeoPackage (.gpkg)
            if (files.length === 1) {
                const name = files[0].name.toLowerCase();
                if (name.endsWith('.zip') || name.endsWith('.shz')) {
                    this.selectedFileName = files[0].name;
                    await this.uploadShapefile(files[0], confirmed);
                    return;
                }
                if (name.endsWith('.gpkg')) {
                    this.selectedFileName = files[0].name;
                    await this.uploadShapefile(files[0], confirmed);
                    return;
                }
            }

            // Case 2: Multiple shapefile components
            const shapefileComponents = this.validateShapefileComponents(files);
            if (shapefileComponents.valid) {
                // Use the .shp filename for display and zip naming
                const shpFile = shapefileComponents.files.find((f) =>
                    f.name.toLowerCase().endsWith('.shp')
                );
                this.originalShpBasename = shpFile
                    ? shpFile.name.replace('.shp', '')
                    : 'shapefile';
                this.selectedFileName = shpFile
                    ? shpFile.name.replace('.shp', ' (components)')
                    : 'Shapefile components';

                // Create a zip on the fly
                await this.createAndUploadShapefileZip(
                    shapefileComponents.files,
                    confirmed
                );
            } else {
                this.uploadError =
                    shapefileComponents.error ||
                    'Invalid file selection. Please select a single .zip/.shz/.gpkg file OR all required shapefile components (.shp, .shx, .dbf, .prj)';
                this.clearFileInput();

                // Auto-clear error after 10 seconds
                setTimeout(() => {
                    this.uploadError = null;
                }, 10000);
            }

            this.pendingUpload = null;
        },

        validateShapefileComponents: function (files) {
            const allowedExtensions = ['.shp', '.shx', '.dbf', '.prj'];
            const requiredExtensions = ['.shp', '.shx', '.dbf']; // .prj is optional
            const fileMap = new Map();

            // Check each file extension
            for (let file of files) {
                const ext = file.name
                    .substring(file.name.lastIndexOf('.'))
                    .toLowerCase();
                if (!allowedExtensions.includes(ext)) {
                    return {
                        valid: false,
                        error: `Invalid file type: ${file.name}. Allowed: .shp, .shx, .dbf, .prj`,
                    };
                }
                fileMap.set(ext, file);
            }

            // Check for required components
            const missingComponents = requiredExtensions.filter(
                (ext) => !fileMap.has(ext)
            );
            if (missingComponents.length > 0) {
                return {
                    valid: false,
                    error: `Missing required shapefile components: ${missingComponents.join(', ')}`,
                };
            }

            return {
                valid: true,
                files: Array.from(fileMap.values()),
            };
        },

        createAndUploadShapefileZip: async function (files, confirmed = false) {
            this.uploadingShapefile = true;
            this.uploadProgress = 0;
            this.uploadStatus = 'Creating zip file...';

            try {
                // Use JSZip to create a zip file
                const JSZip = (await import('jszip')).default;
                const zip = new JSZip();

                // Add each file to the zip
                files.forEach((file) => {
                    zip.file(file.name, file);
                });

                // Generate the zip file
                this.uploadStatus = 'Compressing files...';
                const content = await zip.generateAsync(
                    {
                        type: 'blob',
                        compression: 'DEFLATE',
                        compressionOptions: { level: 6 },
                    },
                    (metadata) => {
                        // Update progress during compression
                        this.uploadProgress = Math.round(metadata.percent);
                        this.uploadStatus = `Compressing... ${this.uploadProgress}%`;
                    }
                );

                // Create a File object from the blob
                const zipFileName = `${this.originalShpBasename}_${Date.now()}.zip`;
                const zipFile = new File([content], zipFileName, {
                    type: 'application/zip',
                });

                // Upload the generated zip
                await this.uploadShapefile(zipFile, confirmed);
            } catch (error) {
                console.error('Error creating zip file:', error);
                this.uploadError = 'Failed to create zip file from components';
                this.uploadingShapefile = false;
                this.clearFileInput();
            }
        },

        clearFileInput: function () {
            if (this.$refs.shapefileInput) {
                this.$refs.shapefileInput.value = '';
                // For multiple file input, we need to clear differently
                if (this.$refs.shapefileInput.files) {
                    this.$refs.shapefileInput.files = null;
                }
            }
        },

        uploadShapefile: async function (file, confirmed = false) {
            this.uploadingShapefile = true;
            this.uploadProgress = 0;
            this.uploadStatus = 'Preparing upload...';
            this.uploadError = null;
            this.uploadSuccess = false;

            const formData = new FormData();
            formData.append('shapefile', file);
            formData.append('proposal_id', this.proposalId);
            formData.append('confirm_replace', confirmed ? 'true' : 'false');

            let progressInterval = null;

            try {
                const url = helpers.add_endpoint_join(
                    this.api_endpoints.proposal,
                    this.proposalId + '/upload_shapefile/'
                );

                const csrfToken = helpers.getCookie('csrftoken');

                // Simulate upload progress
                progressInterval = setInterval(() => {
                    if (this.uploadProgress < 90) {
                        this.uploadProgress += 10;
                        this.uploadStatus = `Uploading... ${this.uploadProgress}%`;
                    }
                }, 300);

                const response = await fetch(url, {
                    method: 'POST',
                    body: formData,
                    headers: {
                        'X-CSRFToken': csrfToken,
                    },
                });

                clearInterval(progressInterval);

                const data = await response.json();

                if (data.requires_confirmation) {
                    this.uploadingShapefile = false;
                    this.clearFileInput();

                    const result = await Swal.fire({
                        title: 'Replace Existing Shapefile?',
                        html: `
                            <div style="text-align: left;">
                                <p>${data.message}</p>
                                <p>Existing file: <strong>${data.existing_filename}</strong></p>
                                <p style="font-weight: bold; color: #dc3545; margin-top: 15px;">This action cannot be undone!</p>
                            </div>
                        `,
                        icon: 'warning',
                        showCancelButton: true,
                        confirmButtonText: 'Yes, Replace',
                        cancelButtonText: 'Cancel',
                        confirmButtonColor: '#dc3545',
                    });

                    if (result.isConfirmed) {
                        // Retry with confirmation
                        formData.set('confirm_replace', 'true');
                        this.uploadShapefile(file, true);
                    }
                    return;
                }

                this.uploadProgress = 100;
                this.uploadStatus = 'Upload complete, processing...';

                if (!response.ok) {
                    if (data.missing_mandatory) {
                        const missingList = data.missing_mandatory
                            .map(function (f) {
                                return (
                                    '<li style="margin-left: 20px;"><strong>' +
                                    f +
                                    '</strong></li>'
                                );
                            })
                            .join('');
                        Swal.fire({
                            icon: 'error',
                            title: 'Missing Mandatory Attributes',
                            html:
                                '<div style="text-align: left;">' +
                                '<p>The shapefile is missing the following mandatory attribute(s):</p>' +
                                '<ul style="margin-top: 8px;">' +
                                missingList +
                                '</ul>' +
                                '<p style="margin-top: 12px;">Please update your shapefile to include these columns and try again.</p>' +
                                '</div>',
                            confirmButtonText: 'OK',
                            confirmButtonColor: '#3085d6',
                        });
                        this.clearFileInput();
                        this.uploadingShapefile = false;
                        return;
                    }
                    if (data.error === 'max_polygons_exceeded') {
                        Swal.fire({
                            icon: 'error',
                            title: 'Too Many Polygons',
                            html:
                                '<div style="text-align: left;">' +
                                '<p>The shapefile contains <strong>' +
                                data.feature_count +
                                '</strong> polygons, ' +
                                'which exceeds the maximum of <strong>' +
                                data.max_polygons +
                                '</strong>.</p>' +
                                '<p style="margin-top: 12px;">Please reduce the number of polygons and try again.</p>' +
                                '</div>',
                            confirmButtonText: 'OK',
                            confirmButtonColor: '#3085d6',
                        });
                        this.clearFileInput();
                        this.uploadingShapefile = false;
                        return;
                    }
                    if (data.type_errors) {
                        const typeList = data.type_errors
                            .map(function (msg) {
                                return (
                                    '<li style="margin-left: 20px;">' +
                                    msg +
                                    '</li>'
                                );
                            })
                            .join('');
                        Swal.fire({
                            icon: 'error',
                            title: 'Data Type Mismatch',
                            html:
                                '<div style="text-align: left;">' +
                                '<p>The shapefile has attributes with incorrect data types:</p>' +
                                '<ul style="margin-top: 8px;">' +
                                typeList +
                                '</ul>' +
                                '<p style="margin-top: 12px;">Please correct these columns in your shapefile and try again.</p>' +
                                '</div>',
                            confirmButtonText: 'OK',
                            confirmButtonColor: '#3085d6',
                        });
                        this.clearFileInput();
                        this.uploadingShapefile = false;
                        return;
                    }
                    throw new Error(
                        data.error || data.message || 'Upload failed'
                    );
                }

                if (data.success && data.proposal) {
                    this.uploadSuccess = true;
                    this.uploadStatus = 'Shapefile processed successfully!';

                    // CRITICAL: Reset processing status to draft when new shapefile uploaded
                    data.proposal.processing_status = 'draft';
                    data.proposal.processing_status_id = 'Draft';

                    // CRITICAL: Update the proposal data first
                    this.$emit('refreshFromResponse', data.proposal);

                    // Wait for the data to propagate
                    await this.$nextTick();

                    // Force map to refresh by incrementing the key
                    this.componentMapKey++;

                    // Refresh workflow options to update button states
                    this.fetchWorkflowOptions();

                    // Then trigger map refresh with multiple approaches
                    this.refreshMapAfterUpload();

                    // Show success message
                    Swal.fire({
                        icon: 'success',
                        title: 'Upload Successful',
                        html: `
                            <div style="text-align: center;">
                                <p>${data.feature_count} features loaded from shapefile</p>
                            </div>
                        `,
                        timer: 2000,
                        showConfirmButton: false,
                    });

                    // Clear success message after 5 seconds
                    setTimeout(() => {
                        this.uploadSuccess = false;
                    }, 5000);
                } else {
                    throw new Error(
                        data.message || 'Unexpected response from server'
                    );
                }
            } catch (error) {
                console.error('Error uploading shapefile:', error);

                if (progressInterval) {
                    clearInterval(progressInterval);
                }

                this.uploadError =
                    error.message || 'Failed to upload shapefile';

                setTimeout(() => {
                    this.uploadError = null;
                }, 10000);
            } finally {
                this.uploadingShapefile = false;
                this.uploadProgress = 0;
                this.uploadStatus = '';
                this.clearFileInput();
            }
        },

        refreshMapAfterUpload: function () {
            console.log('Refreshing map after upload...');

            // Wait for Vue to update the DOM
            this.$nextTick(() => {
                // Approach 1: Direct map refresh method
                if (this.$refs.component_map) {
                    console.log('Calling forceToRefreshMap on component_map');
                    if (this.$refs.component_map.forceToRefreshMap) {
                        this.$refs.component_map.forceToRefreshMap();
                    }

                    // Approach 2: If forceToRefreshMap doesn't exist, try to update layers directly
                    if (this.$refs.component_map.map) {
                        console.log('Direct map update - updating size');
                        this.$refs.component_map.map.updateSize();
                    }

                    // Approach 3: Force map layer updates if available
                    if (
                        this.$refs.component_map.layer1 &&
                        this.proposal.shapefile_json
                    ) {
                        console.log('Updating layer1 with new geometry');
                        this.$refs.component_map.updateLayer1(
                            this.proposal.shapefile_json
                        );
                    }

                    // Approach 4: Emit event to map component
                    this.$refs.component_map.$emit('refresh-geometries');
                } else {
                    console.warn('component_map ref not available');
                }

                // Approach 5: Also try to refresh polygon cohort table
                this.refreshPolygonCohortTable();
            });

            // Additional refresh after a short delay to ensure everything is loaded
            setTimeout(() => {
                if (this.$refs.component_map && this.$refs.component_map.map) {
                    console.log('Delayed map update');
                    this.$refs.component_map.map.updateSize();
                    if (
                        this.$refs.component_map.layer1 &&
                        this.proposal.shapefile_json
                    ) {
                        this.$refs.component_map.updateLayer1(
                            this.proposal.shapefile_json
                        );
                    }
                }
            }, 500);
        },

        refreshPolygonCohortTable: function () {
            console.log('Refreshing polygon cohort table from parent');
            if (
                this.$refs.component_map &&
                this.$refs.component_map.$refs.polygonCohortTable
            ) {
                this.$refs.component_map.$refs.polygonCohortTable.refreshData();
            } else {
                console.warn('PolygonCohortTable ref not found');
                setTimeout(() => {
                    const tableComponent = document.querySelector(
                        '[data-table="polygon-cohort"]'
                    );
                    if (tableComponent && tableComponent.__vue__) {
                        tableComponent.__vue__.refreshData();
                    }
                }, 500);
            }
        },

        confirmDeleteShapefile: function () {
            Swal.fire({
                title: 'Delete Shapefile?',
                html: `
                    <div style="text-align: left;">
                        <p>Are you sure you want to delete the current shapefile?</p>
                        <p>This will:</p>
                        <ul style="margin-top: 5px;">
                            <li>Permanently delete the file from the server</li>
                            <li>Clear all geometry data from the proposal</li>
                            <li>Remove any generated polygons and cohorts</li>
                        </ul>
                        <p style="font-weight: bold; color: #dc3545; margin-top: 15px;">This action cannot be undone!</p>
                    </div>
                `,
                icon: 'warning',
                showCancelButton: true,
                confirmButtonText: 'Yes, Delete',
                cancelButtonText: 'Cancel',
                confirmButtonColor: '#dc3545',
            }).then((result) => {
                if (result.isConfirmed) {
                    this.deleteShapefile();
                }
            });
        },

        deleteShapefile: async function () {
            this.uploadingShapefile = true;

            try {
                const url = helpers.add_endpoint_join(
                    this.api_endpoints.proposal,
                    this.proposalId + '/delete_shapefile/'
                );

                const csrfToken = helpers.getCookie('csrftoken');

                const response = await fetch(url, {
                    method: 'DELETE',
                    headers: {
                        'X-CSRFToken': csrfToken,
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        proposal_id: this.proposalId,
                    }),
                });

                if (!response.ok) {
                    const data = await response.json();
                    throw new Error(data.error || 'Failed to delete shapefile');
                }

                const data = await response.json();

                if (data.success) {
                    // Clear local state
                    this.selectedFileName = '';

                    // Update proposal data
                    if (data.proposal) {
                        this.$emit('refreshFromResponse', data.proposal);
                    }

                    Swal.fire({
                        icon: 'success',
                        title: 'Deleted',
                        text: 'Shapefile deleted successfully',
                        timer: 2000,
                        showConfirmButton: false,
                    });

                    // Refresh map
                    this.refreshMapAfterProcessing();
                }
            } catch (error) {
                console.error('Error deleting shapefile:', error);

                Swal.fire({
                    icon: 'error',
                    title: 'Error',
                    text: error.message || 'Failed to delete shapefile',
                });
            } finally {
                this.uploadingShapefile = false;
            }
        },

        // Shapefile Processing Methods
        openProcessDialog: function () {
            if (!this.hasShapefile) {
                Swal.fire({
                    icon: 'warning',
                    title: 'No Shapefile',
                    text: 'Please upload a shapefile first',
                    confirmButtonColor: '#3085d6',
                });
                return;
            }

            const defaultThreshold = helpers.getSilrecSetting(
                'sliverAreaLengthThreshold',
                5.0
            );

            Swal.fire({
                title: 'Process Shapefile',
                html: `
                    <div style="padding: 5px 0;">
                        <div style="font-size: 0.85em; color: #6c757d; text-align: center; margin-bottom: 10px;">
                            Sliver Area/Length Threshold: <strong>${defaultThreshold}</strong>
                        </div>
                    </div>
                `,
                icon: 'question',
                showCancelButton: true,
                confirmButtonText: 'Process',
                cancelButtonText: 'Cancel',
                confirmButtonColor: '#28a745',
                cancelButtonColor: '#6c757d',
                showLoaderOnConfirm: true,
                preConfirm: () => {
                    return { threshold: defaultThreshold };
                },
            }).then((result) => {
                if (result.isConfirmed && result.value) {
                    this.processShapefile(result.value.threshold);
                }
            });
        },

        // Two-stage entry point: identify slivers first, prompt if needed, then process.
        processShapefile: async function (threshold) {
            Swal.fire({
                title: 'Checking for Slivers',
                html: 'Identifying slivers that may need your review...',
                allowOutsideClick: false,
                allowEscapeKey: false,
                showConfirmButton: false,
                didOpen: () => {
                    Swal.showLoading();
                },
            });

            this.processingShapefile = true;
            this.processError = null;

            try {
                const review = await this.identifySlivers(threshold);
                Swal.close();

                if (review.prompted && review.prompted.length > 0) {
                    // Slivers need a user decision — open the map review.
                    this.pendingThreshold = threshold;
                    this.sliverReviewData = review;
                    this.showSliverReview = true;
                    this.processingShapefile = false;
                } else {
                    // No prompts (all objectives auto_merge=True) — process as before.
                    await this.doProcessShapefile(threshold, {});
                }
            } catch (error) {
                Swal.close();
                await Swal.fire({
                    icon: 'error',
                    title: 'Sliver Identification Failed',
                    html: `<div style="text-align: center;"><p style="color: #dc3545;">${error.message || 'An error occurred while identifying slivers'}</p></div>`,
                    confirmButtonColor: '#dc3545',
                });
                this.processError = error.message;
                this.processingShapefile = false;
            }
        },

        identifySlivers: async function (threshold) {
            const url = helpers.add_endpoint_join(
                this.api_endpoints.proposal,
                this.proposalId + '/identify_slivers/'
            );
            const csrfToken = helpers.getCookie('csrftoken');
            const response = await fetch(url, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken,
                },
                body: JSON.stringify({
                    threshold: threshold,
                    user_id: this.currentUserId,
                    proposal_id: this.proposalId,
                    store_snapshot: true,
                }),
            });
            const data = await response.json();
            if (!response.ok) {
                throw new Error(
                    data.error || data.message || 'Failed to identify slivers'
                );
            }
            if (!data.success) {
                throw new Error(
                    data.error || data.message || 'Sliver identification failed'
                );
            }
            return data;
        },

        onSliverDecisionComplete: async function (decisions) {
            this.showSliverReview = false;
            const threshold = this.pendingThreshold;
            this.pendingThreshold = null;
            this.sliverReviewData = null;
            await this.doProcessShapefile(threshold, decisions || {});
        },

        cancelSliverReview: function () {
            this.showSliverReview = false;
            this.pendingThreshold = null;
            this.sliverReviewData = null;
            this.processingShapefile = false;
        },

        onSliverSave: async function (decisions) {
            const url = helpers.add_endpoint_join(
                this.api_endpoints.proposal,
                this.proposalId + '/save_sliver_decisions/'
            );
            const csrfToken = helpers.getCookie('csrftoken');
            try {
                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                    body: JSON.stringify({
                        user_id: this.currentUserId,
                        proposal_id: this.proposalId,
                        merge_decisions: decisions || {},
                    }),
                });
                const data = await response.json();
                if (!response.ok || !data.success) {
                    throw new Error(
                        data.error || data.message || 'Failed to save decisions'
                    );
                }
                this.cancelSliverReview();
                await Swal.fire({
                    icon: 'success',
                    title: 'Decisions saved',
                    text: 'Your sliver selections have been saved.',
                    timer: 2000,
                    showConfirmButton: false,
                });
            } catch (error) {
                console.error('Error saving sliver decisions:', error);
                await Swal.fire({
                    icon: 'error',
                    title: 'Save Failed',
                    text: error.message || 'Failed to save sliver decisions',
                    confirmButtonColor: '#dc3545',
                });
            }
        },

        onSliverBackdropClick: function () {
            // Route backdrop clicks through the correct close handler.
            if (this.showSliverReviewReadOnly) {
                this.cancelSliverReviewReadOnly();
            } else if (
                this.$refs.sliverReview &&
                this.$refs.sliverReview.requestClose
            ) {
                this.$refs.sliverReview.requestClose();
            } else {
                this.cancelSliverReview();
            }
        },

        openSliverReviewReadOnly: async function () {
            Swal.fire({
                title: 'Loading Review',
                html: 'Loading sliver merge review...',
                allowOutsideClick: false,
                showConfirmButton: false,
                didOpen: () => {
                    Swal.showLoading();
                },
            });
            try {
                const url = helpers.add_endpoint_join(
                    this.api_endpoints.proposal,
                    this.proposalId + '/sliver_review/'
                );
                const csrfToken = helpers.getCookie('csrftoken');
                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                    body: JSON.stringify({
                        user_id: this.currentUserId,
                        proposal_id: this.proposalId,
                    }),
                });
                const data = await response.json();
                Swal.close();
                if (!response.ok || !data.success) {
                    throw new Error(
                        data.error || data.message || 'Failed to load review'
                    );
                }
                this.sliverReviewReadOnlyData = data;
                this.showSliverReviewReadOnly = true;
            } catch (error) {
                console.error('Error loading sliver review:', error);
                Swal.close();
                await Swal.fire({
                    icon: 'error',
                    title: 'Load Failed',
                    text: error.message || 'Failed to load sliver review',
                    confirmButtonColor: '#dc3545',
                });
            }
        },

        cancelSliverReviewReadOnly: function () {
            this.showSliverReviewReadOnly = false;
            this.sliverReviewReadOnlyData = null;
        },

        doProcessShapefile: async function (threshold, mergeDecisions) {
            Swal.fire({
                title: 'Processing Shapefile',
                html: 'Please wait while the shapefile is being processed...',
                allowOutsideClick: false,
                allowEscapeKey: false,
                showConfirmButton: false,
                didOpen: () => {
                    Swal.showLoading();
                },
            });

            this.processingShapefile = true;
            this.processError = null;

            try {
                const url = helpers.add_endpoint_join(
                    this.api_endpoints.proposal,
                    this.proposalId + '/process_shapefile/'
                );

                const csrfToken = helpers.getCookie('csrftoken');

                const payload = {
                    threshold: threshold,
                    user_id: this.currentUserId,
                    proposal_id: this.proposalId,
                    merge_decisions: mergeDecisions || {},
                };

                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                    body: JSON.stringify(payload),
                });

                const data = await response.json();

                Swal.close();

                if (!response.ok) {
                    throw new Error(
                        data.error ||
                            data.message ||
                            'Failed to process shapefile'
                    );
                }

                if (data.success) {
                    if (data.warnings && data.warnings.length) {
                        await Swal.fire({
                            icon: 'warning',
                            title: 'Processing Complete with Warnings',
                            html: `
                                <div style="text-align: left;">
                                    <p>${data.message || 'Shapefile processed with warnings'}</p>
                                    <div style="margin-top: 10px; max-height: 150px; overflow-y: auto;">
                                        <ul style="margin: 0; padding-left: 20px;">
                                            ${data.warnings.map((w) => `<li style="font-size: 0.9em;">${w}</li>`).join('')}
                                        </ul>
                                    </div>
                                </div>
                            `,
                            confirmButtonColor: '#ffc107',
                        });
                    } else {
                        await Swal.fire({
                            icon: 'success',
                            title: 'Success',
                            html: `
                                <div style="text-align: center;">
                                    <p>${data.message || 'Shapefile processed successfully!'}</p>
                                    ${data.feature_count ? `<p style="font-size: 0.9em; color: #6c757d;">Features processed: ${data.feature_count}</p>` : ''}
                                    ${
                                        data.dump_info &&
                                        data.dump_info.dump_filename
                                            ? `
                                        <hr style="margin: 10px 0;">
                                        <div style="font-size: 0.85em; color: #495057; text-align: left;">
                                            <p><strong>Database Export:</strong></p>
                                            <p>File: <code>${data.dump_info.dump_filename}</code></p>
                                            <p>Size: ${(data.dump_info.dump_size_bytes / 1024 / 1024).toFixed(2)} MB</p>
                                        </div>
                                    `
                                            : ''
                                    }
                                </div>
                            `,
                            confirmButtonColor: '#28a745',
                            timer: 2000,
                        });
                    }

                    // Update the proposal data with the processed version
                    if (data.proposal) {
                        data.proposal.processing_status =
                            'processing_shapefile';
                        data.proposal.processing_status_id =
                            'Processing Shapefile';
                        this.$emit('refreshFromResponse', data.proposal);
                    }

                    // Refresh the map
                    this.refreshMapAfterProcessing();

                    // Refresh workflow options to update button states
                    this.fetchWorkflowOptions();
                } else {
                    throw new Error(data.message || 'Unknown error occurred');
                }
            } catch (error) {
                console.error('Error processing shapefile:', error);

                Swal.close();

                await Swal.fire({
                    icon: 'error',
                    title: 'Processing Failed',
                    html: `
                        <div style="text-align: center;">
                            <p style="color: #dc3545;">${error.message || 'An error occurred while processing the shapefile'}</p>
                        </div>
                    `,
                    confirmButtonColor: '#dc3545',
                });

                this.processError = error.message;
            } finally {
                this.processingShapefile = false;
            }
        },

        refreshMapAfterProcessing: function () {
            this.$nextTick(() => {
                if (
                    this.$refs.component_map &&
                    this.$refs.component_map.forceToRefreshMap
                ) {
                    setTimeout(() => {
                        this.$refs.component_map.forceToRefreshMap();
                    }, 500);
                }
            });
        },

        refreshPolygonCohortTable: function () {
            console.log('Refreshing polygon cohort table from parent');
            if (
                this.$refs.component_map &&
                this.$refs.component_map.$refs.polygonCohortTable
            ) {
                this.$refs.component_map.$refs.polygonCohortTable.refreshData();
            } else {
                console.warn('PolygonCohortTable ref not found');
                setTimeout(() => {
                    const tableComponent = document.querySelector(
                        '[data-table="polygon-cohort"]'
                    );
                    if (tableComponent && tableComponent.__vue__) {
                        tableComponent.__vue__.refreshData();
                    }
                }, 500);
            }
        },

        openKeepDialog: function () {
            Swal.fire({
                title: 'Keep Changes',
                html:
                    '<div style="text-align: left;">' +
                    '<p style="font-size: 0.9em; color: #6c757d; margin-bottom: 10px;">' +
                    'This will write all processing results to the database and move the proposal to <strong>With Operator</strong> status.' +
                    '</p>' +
                    '<p>Are you sure you want to keep these changes?</p>' +
                    '<p style="font-weight: bold; color: #dc3545;">This action cannot be undone via the Revert button!</p>' +
                    '<p>This will:</p>' +
                    '<ul style="margin-top: 5px;">' +
                    '<li>Write polygon, cohort, and assignment records to the database</li>' +
                    '<li>Move the proposal to With Operator status</li>' +
                    '<li>Send a notification email</li>' +
                    '</ul>' +
                    '</div>',
                icon: 'warning',
                showCancelButton: true,
                confirmButtonText: 'Yes, Keep Changes',
                cancelButtonText: 'Cancel',
                confirmButtonColor: '#28a745',
                cancelButtonColor: '#6c757d',
                showLoaderOnConfirm: true,
                preConfirm: () => {
                    return this.keepProcessing();
                },
            }).then((result) => {
                if (result.isConfirmed && result.value) {
                    // Success message already shown in keep method
                }
            });
        },

        keepProcessing: async function () {
            this.keepingShapefile = true;
            try {
                const url = helpers.add_endpoint_join(
                    this.api_endpoints.proposal,
                    this.proposalId + '/workflow_options/'
                );
                const csrfToken = helpers.getCookie('csrftoken');
                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                    body: JSON.stringify({ transition: 'keep' }),
                });
                const data = await response.json();
                if (!response.ok) {
                    throw new Error(data.error || 'Keep action failed');
                }
                if (data.success && data.proposal) {
                    data.proposal.processing_status = 'with_operator';
                    data.proposal.processing_status_id = 'With Operator';
                    this.$emit('refreshFromResponse', data.proposal);
                    this.fetchWorkflowOptions();
                    Swal.fire({
                        icon: 'success',
                        title: 'Changes Kept',
                        text: 'Proposal moved to With Operator status.',
                        timer: 2000,
                        showConfirmButton: false,
                    });
                }
            } catch (error) {
                console.error('Error in keep action:', error);
                Swal.fire({
                    icon: 'error',
                    title: 'Keep Failed',
                    text: error.message || 'An error occurred',
                });
            } finally {
                this.keepingShapefile = false;
            }
        },

        openRevertDialog: function () {
            var isSavepoint =
                this.workflowOptions &&
                this.workflowOptions.revert_method === 'savepoint';
            var methodLabel = isSavepoint
                ? 'savepoint backup'
                : 'pg_dump backup';
            Swal.fire({
                title: 'Revert Changes',
                html:
                    '<div style="text-align: left;">' +
                    '<p style="font-size: 0.9em; color: #6c757d; margin-bottom: 10px;">' +
                    'This will restore the database from the most recent ' +
                    methodLabel +
                    ' for this proposal.' +
                    '</p>' +
                    '<p>Are you sure you want to revert all changes made by the last shapefile processing operation?</p>' +
                    '<p style="font-weight: bold; color: #dc3545;">This action cannot be undone!</p>' +
                    '<p>This will:</p>' +
                    '<ul style="margin-top: 5px;">' +
                    '<li>Restore the database to its state before processing</li>' +
                    '<li>Remove any new polygons and cohorts created</li>' +
                    '<li>Restore original geometry data</li>' +
                    '</ul>' +
                    '</div>',
                icon: 'warning',
                showCancelButton: true,
                confirmButtonText: 'Yes, Restore Database',
                cancelButtonText: 'Cancel',
                confirmButtonColor: '#dc3545',
                cancelButtonColor: '#6c757d',
                showLoaderOnConfirm: true,
                preConfirm: () => {
                    return this.revertShapefileProcessing();
                },
            }).then((result) => {
                if (result.isConfirmed && result.value) {
                    // Success message already shown in revert method
                }
            });
        },

        revertShapefileProcessing: async function () {
            this.revertingShapefile = true;
            this.revertError = null;

            // Show processing dialog during the restore
            var isSavepoint =
                this.workflowOptions &&
                this.workflowOptions.revert_method === 'savepoint';
            var progressTitle = isSavepoint
                ? 'Reverting via Savepoint'
                : 'Restoring Database';
            var progressHtml = isSavepoint
                ? 'Restoring baseline tables from savepoint backup. This may take a moment...'
                : 'Running pg_restore from the pg_dump backup. This may take a moment...';

            Swal.fire({
                title: progressTitle,
                html: progressHtml,
                allowOutsideClick: false,
                allowEscapeKey: false,
                showConfirmButton: false,
                didOpen: () => {
                    Swal.showLoading();
                },
            });

            try {
                const url = helpers.add_endpoint_join(
                    this.api_endpoints.proposal,
                    this.proposalId + '/revert_shapefile_processing/'
                );

                const csrfToken = helpers.getCookie('csrftoken');

                const payload = {
                    user_id: this.currentUserId,
                    proposal_id: this.proposalId,
                };

                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                    body: JSON.stringify(payload),
                });

                const data = await response.json();

                Swal.close();

                if (!response.ok) {
                    throw new Error(
                        data.error || data.message || 'Failed to revert changes'
                    );
                }

                if (data.success) {
                    if (data.method === 'savepoint' && data.verification) {
                        var v = data.verification;
                        var tableRows = '';
                        for (var tbl in v.tables) {
                            var t = v.tables[tbl];
                            var rowIcon = t.row_match ? '✅' : '❌';
                            var chkIcon = t.checksum_match ? '✅' : '⚠️';
                            tableRows +=
                                '<tr><td>' +
                                tbl +
                                '</td><td>' +
                                t.row_count_before +
                                '</td><td>' +
                                t.row_count_after +
                                '</td><td>' +
                                rowIcon +
                                '</td><td>' +
                                chkIcon +
                                '</td></tr>';
                        }
                        await Swal.fire({
                            icon: v.success ? 'success' : 'warning',
                            title: v.success
                                ? 'Revert Verified'
                                : 'Revert Completed with Notes',
                            html: `
                                <div style="text-align: center;">
                                    <p>${data.message || 'Database reverted via savepoint'}</p>
                                    <hr style="margin: 10px 0;">
                                    <div style="font-size: 0.85em; color: #495057; text-align: left;">
                                        <table style="width: 100%; border-collapse: collapse;">
                                            <thead><tr style="border-bottom: 1px solid #dee2e6;">
                                                <th style="padding: 4px 8px; text-align: left;">Table</th>
                                                <th style="padding: 4px 8px; text-align: right;">Rows Before</th>
                                                <th style="padding: 4px 8px; text-align: right;">Rows After</th>
                                                <th style="padding: 4px 8px; text-align: center;">Rows</th>
                                                <th style="padding: 4px 8px; text-align: center;">Checksum</th>
                                            </tr></thead>
                                            <tbody>${tableRows}</tbody>
                                        </table>
                                    </div>
                                </div>
                            `,
                            confirmButtonColor: v.success
                                ? '#28a745'
                                : '#ffc107',
                        });
                    } else if (data.warnings && data.warnings.length > 0) {
                        var v = data.verification;
                        var tableRows = '';
                        for (var tbl in v.tables) {
                            var t = v.tables[tbl];
                            var icon = t.match ? '✅' : '❌';
                            tableRows +=
                                '<tr><td>' +
                                tbl +
                                '</td><td>' +
                                t.row_count_before +
                                '</td><td>' +
                                t.row_count_after +
                                '</td><td>' +
                                icon +
                                '</td></tr>';
                        }
                        await Swal.fire({
                            icon: v.success ? 'success' : 'error',
                            title: v.success
                                ? 'Revert Verified'
                                : 'Revert Verification Failed',
                            html: `
                                <div style="text-align: center;">
                                    <p>${data.message || 'Database reverted via savepoint'}</p>
                                    <hr style="margin: 10px 0;">
                                    <div style="font-size: 0.85em; color: #495057; text-align: left;">
                                        <table style="width: 100%; border-collapse: collapse;">
                                            <thead><tr style="border-bottom: 1px solid #dee2e6;">
                                                <th style="padding: 4px 8px; text-align: left;">Table</th>
                                                <th style="padding: 4px 8px; text-align: right;">Rows Before</th>
                                                <th style="padding: 4px 8px; text-align: right;">Rows After</th>
                                                <th style="padding: 4px 8px; text-align: center;">Match</th>
                                            </tr></thead>
                                            <tbody>${tableRows}</tbody>
                                        </table>
                                    </div>
                                </div>
                            `,
                            confirmButtonColor: v.success
                                ? '#28a745'
                                : '#dc3545',
                        });
                    } else {
                        await Swal.fire({
                            icon: 'success',
                            title: 'Restore Successful',
                            html: `
                                <div style="text-align: center;">
                                    <p>${data.message || 'Data restored successfully'}</p>
                                    ${
                                        data.dump_info &&
                                        data.dump_info.dump_filename
                                            ? `
                                        <hr style="margin: 10px 0;">
                                        <div style="font-size: 0.85em; color: #495057; text-align: left;">
                                            <p><strong>Restored from dump:</strong></p>
                                            <p>File: <code>${data.dump_info.dump_filename}</code></p>
                                            ${data.dump_info.restored_at ? `<p>Restored at: ${new Date(data.dump_info.restored_at).toLocaleString()}</p>` : ''}
                                            ${data.dump_info.dump_size_bytes ? `<p>Size: ${(data.dump_info.dump_size_bytes / 1024 / 1024).toFixed(2)} MB</p>` : ''}
                                        </div>
                                    `
                                            : ''
                                    }
                                </div>
                            `,
                            confirmButtonColor: '#28a745',
                        });
                    }

                    if (data.proposal) {
                        data.proposal.processing_status = 'draft';
                        data.proposal.processing_status_id = 'Draft';
                        this.$emit('refreshFromResponse', data.proposal);
                    }

                    this.refreshMapAfterProcessing();
                    this.refreshPolygonCohortTable();
                    this.fetchWorkflowOptions();
                } else {
                    throw new Error(data.message || 'Unknown error occurred');
                }
            } catch (error) {
                console.error('Error reverting changes:', error);

                Swal.close();

                await Swal.fire({
                    icon: 'error',
                    title: 'Restore Failed',
                    html: `
                        <div style="text-align: center;">
                            <p style="color: #dc3545;">${error.message || 'An error occurred while restoring the database'}</p>
                        </div>
                    `,
                    confirmButtonColor: '#dc3545',
                });

                this.revertError = error.message;
            } finally {
                this.revertingShapefile = false;
            }
        },

        fetchWorkflowOptions: async function () {
            if (!this.proposalId) {
                this.workflowOptions = null;
                this.workflowOptionsLoaded = false;
                return;
            }
            try {
                const url = helpers.add_endpoint_join(
                    this.api_endpoints.proposal,
                    this.proposalId + '/workflow_options/'
                );
                const response = await fetch(url);
                if (!response.ok) return;
                const data = await response.json();
                this.workflowOptions = data;
                this.workflowOptionsLoaded = true;
                this.dumpFileExists = data.has_dump === true;
            } catch (e) {
                this.workflowOptions = null;
                this.workflowOptionsLoaded = false;
            }
        },

        checkDumpFileExists: async function () {
            if (!this.proposalId) return;
            try {
                const url = helpers.add_endpoint_join(
                    this.api_endpoints.proposal,
                    this.proposalId + '/revert_shapefile_processing/'
                );
                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': helpers.getCookie('csrftoken'),
                    },
                    body: JSON.stringify({
                        proposal_id: this.proposalId,
                        check_only: true,
                    }),
                });
                if (!response.ok) {
                    this.dumpFileExists = false;
                    return;
                }
                const data = await response.json();
                this.dumpFileExists = data.has_dump === true;
            } catch (e) {
                this.dumpFileExists = false;
            }
        },
    },

    watch: {
        'proposal.shapefile_json': {
            handler: function (newVal, oldVal) {
                if (
                    newVal &&
                    JSON.stringify(newVal) !== JSON.stringify(oldVal)
                ) {
                    console.log('Shapefile JSON changed, refreshing map');
                    this.refreshMapAfterUpload();
                }
            },
            deep: true,
        },

        // Watch for changes in processed geometries
        'proposal.proposalgeometry_processed': {
            handler: function (newVal, oldVal) {
                if (
                    newVal &&
                    JSON.stringify(newVal) !== JSON.stringify(oldVal)
                ) {
                    console.log('Processed geometry changed, refreshing map');
                    this.refreshMapAfterProcessing();
                }
            },
            deep: true,
        },

        // Watch map key to force re-render if needed
        mapKey: function () {
            console.log('Map key changed, refreshing map');
            this.componentMapKey++;
            this.refreshMapAfterUpload();
        },
    },
};
</script>

<style lang="css" scoped>
/* Shapefile Upload Styles */
.shapefile-upload-container {
    padding: 15px;
    background-color: #f8f9fa;
    border-radius: 4px;
    border: 1px solid #dee2e6;
}

.upload-controls {
    margin-bottom: 10px;
}

.uploaded-filename {
    padding: 8px 12px;
    background-color: #e9ecef;
    border-radius: 4px;
    border: 1px solid #dee2e6;
    font-size: 0.9em;
    max-width: 400px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    display: inline-flex;
    align-items: center;
}

.uploaded-filename button {
    opacity: 0.6;
    transition: opacity 0.2s;
}

.uploaded-filename button:hover {
    opacity: 1;
}

.upload-progress {
    max-width: 400px;
}

.alert {
    max-width: 400px;
}

.upload-info {
    font-size: 0.9em;
}

.upload-info ul {
    margin-top: 5px;
    margin-bottom: 5px;
}

.process-btn {
    min-width: 160px;
}

.revert-btn {
    min-width: 100px;
}

/* Existing styles */
.question-title {
    padding-left: 15px;
}

.section-style {
    padding-left: 15px;
    margin-bottom: 20px;
}

.list-inline-item {
    padding-right: 15px;
}

.section {
    text-transform: capitalize;
}

.list-group {
    margin-bottom: 0;
}

.fixed-top {
    position: fixed;
    top: 56px;
}

.nav-item {
    margin-bottom: 2px;
}

.nav-item > li > a {
    background-color: yellow !important;
    color: #fff;
}

.nav-item > li.active > a,
.nav-item > li.active > a:hover,
.nav-item > li.active > a:focus {
    color: white;
    background-color: blue;
    border: 1px solid #888888;
}

.admin > div {
    display-inline: block;
    vertical-align: top;
    margin-right: 1em;
}

.nav-pills .nav-link {
    border-bottom-left-radius: 0;
    border-bottom-right-radius: 0;
    border-top-left-radius: 0.5em;
    border-top-right-radius: 0.5em;
    margin-right: 0.25em;
}

.nav-pills .nav-link {
    background: lightgray;
}

.nav-pills .nav-link.active {
    background: gray;
}

/* Responsive adjustments */
@media (max-width: 768px) {
    .d-flex.align-items-center.flex-wrap {
        flex-direction: column;
        align-items: flex-start !important;
    }

    .uploaded-filename {
        margin-left: 0 !important;
        margin-top: 10px;
        max-width: 100%;
    }

    .ms-auto {
        margin-left: 0 !important;
        margin-top: 10px;
        width: 100%;
    }

    .revert-btn,
    .process-btn {
        width: 100%;
    }

    .d-flex.gap-2 {
        flex-direction: column;
        width: 100%;
    }
}

/* Sliver Merge Review overlay */
.sliver-review-overlay {
    position: fixed;
    inset: 0;
    z-index: 1050;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 1.5rem;
}
.sliver-review-overlay-backdrop {
    position: absolute;
    inset: 0;
    background: rgba(0, 0, 0, 0.6);
}
.sliver-review-overlay-content {
    position: relative;
    z-index: 1;
    width: 100%;
    max-width: 1100px;
    height: 85vh;
    background: #fff;
    border-radius: 0.5rem;
    box-shadow: 0 10px 40px rgba(0, 0, 0, 0.35);
}
</style>
