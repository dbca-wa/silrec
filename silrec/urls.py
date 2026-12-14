from django.conf import settings
#from django.contrib import admin
from silrec.admin import admin
#from django.conf.urls import url, include
from django.conf.urls import include
from django.urls import path, re_path
from django.contrib.auth.views import LogoutView, LoginView
from django.views.decorators.csrf import csrf_exempt

from django.contrib.auth import logout, login # DEV ONLY
from django.views.generic import TemplateView

from django.conf.urls.static import static
from rest_framework import routers
from silrec import views

from silrec.components.users import api as users_api
from silrec.components.lookups import api as lookups_api
from silrec.components.forest_blocks import api as forest_blocks_api
from silrec.components.main import api as main_api
from silrec.components.proposals import api as proposal_api
from silrec.components.proposals import history_views as proposal_history_views
from silrec.components.main.package_status import package_status_view
from silrec.components.main.sql_query import SqlQueryView, SqlQueryHistoryClearView

from silrec.components.forest_blocks import views as forest_blocks_views
from silrec.components.forest_blocks import journal_history_views as journal_history_views

from silrec.views import DbDumpListView, DbDumpDownloadView, DbDumpDeleteView, GeneratedReportListView, GeneratedReportDownloadView, GeneratedReportDeleteView, SilrecDocView

# API patterns
router = routers.DefaultRouter()
router.include_root_view = False

if settings.INCLUDE_ROOT_VIEW:
        router.include_root_view = True

#router.register(r"users", users_api.UserViewSet)
router.register(r'users', users_api.UserViewSet, basename='users')
router.register("proposal", proposal_api.ProposalViewSet, basename="proposal")
#router.register(r"lookup_tbls", lookups_api.MainViewSet, basename="lookup_tbls")
#router.register(r'cohorts', forest_blocks_api.CohortViewSet, basename='cohorts')
#router.register(r'treatments', forest_blocks_api.TreatmentViewSet, basename='treatments')
router.register(r'polygon', forest_blocks_api.PolygonViewSet, basename='polygon')
router.register(r'polygon2', forest_blocks_api.Polygon2ViewSet, basename='polygon2')
router.register(r'polygon3', forest_blocks_api.PolygonGeometryViewSet, basename='polygon3')
router.register(r'polygoncohorts', forest_blocks_api.PolygonCohortViewSet, basename='polygoncohorts')

router.register(r'ply_paginated',forest_blocks_api.PolygonPaginatedViewSet,"ply_paginated")
router.register(r"proposal_paginated", proposal_api.ProposalPaginatedViewSet, basename="proposal_paginated")

router.register(r"application_types", main_api.ApplicationTypeViewSet)

router.register(r'polygon_cohort_table', forest_blocks_api.PolygonCohortTableViewSet, basename='polygon_cohort_table')

router.register(r'cohorts', forest_blocks_api.CohortViewSet)
router.register(r'treatments', forest_blocks_api.TreatmentViewSet)
router.register(r'treatment-extras', forest_blocks_api.TreatmentXtraViewSet)
router.register(r'operations', forest_blocks_api.OperationViewSet, basename='operations')
router.register(r'prescriptions', forest_blocks_api.PrescriptionViewSet)
router.register(r'silviculturist-comments', forest_blocks_api.SilviculturistCommentViewSet)
router.register(r'polygon_search', forest_blocks_api.PolygonSearchViewSet, basename='polygon_search')

# Lookups
# Add to your existing urlpatterns in urls.py

router.register(r'lookups/cohort-metrics', lookups_api.CohortMetricsLkpViewSet, basename='cohort-metrics')
router.register(r'lookups/machines', lookups_api.MachineLkpViewSet, basename='machines')
router.register(r'lookups/objectives', lookups_api.ObjectiveLkpViewSet, basename='objectives')
router.register(r'lookups/organisations', lookups_api.OrganisationLkpViewSet, basename='organisations')
router.register(r'lookups/regeneration-methods', lookups_api.RegenerationMethodsLkpViewSet, basename='regeneration-methods')
router.register(r'lookups/reschedule-reasons', lookups_api.RescheduleReasonsLkpViewSet, basename='reschedule-reasons')
router.register(r'lookups/spatial-precision', lookups_api.SpatialPrecisionLkpViewSet, basename='spatial-precision')
router.register(r'lookups/species', lookups_api.SpeciesApiLkpViewSet, basename='species')
router.register(r'lookups/tasks', lookups_api.TaskLkpViewSet, basename='tasks')
router.register(r'lookups/task-attributes', lookups_api.TasksAttLkpViewSet, basename='task-attributes')
router.register(r'lookups/treatment-statuses', lookups_api.TreatmentStatusLkpViewSet, basename='treatment-statuses')
router.register(r'lookups/summary', lookups_api.LookupSummaryViewSet, basename='lookup-summary')
router.register(r'survey-assessment-documents', forest_blocks_api.SurveyAssessmentDocumentViewSet, basename='survey_assessment-documents')
router.register(r'reports', proposal_api.SQLReportViewSet, basename='reports')
router.register(r'text_search_field_displays', proposal_api.TextSearchFieldDisplayViewSet, basename='text_search_field_displays')
router.register(r'text_search_model_configs', proposal_api.TextSearchModelConfigViewSet, basename='text_search_model_configs')

api_patterns = [
    #re_path(r'api/', include(router.urls)),
    re_path(r"^api/", include(router.urls)),
    #re_path(r'api/profile$', users_api.GetProfile.as_view(), name='get-profile'),
    #re_path(r"^api/user$", users_api.UserViewSet.as_view(), name="get-user"),
    #re_path(r"^api/cohorts/<int:cohort_id>/get_cohort$", forest_blocks_api.CohortViewSet.as_view({'get': 'get_cohort'}), name="get-cohort"),
    #re_path(r'^api/cohorts/<int:cohort_id>/get_cohort$', forest_blocks_api.CohortViewSet.as_view({'get': 'get_cohort'}), name='get-cohort'),
    re_path(r"^api/proposal_type$", proposal_api.GetProposalType.as_view(), name="get-proposal-type"),
]

urlpatterns = [
    path('admin/package-status/', admin.site.admin_view(package_status_view), name='admin_package_status'),
    re_path(r'admin/', admin.site.urls),
    #re_path(r'', include(api_patterns)),
    re_path(r"", include(api_patterns)),
    re_path(r"^$", views.SilrecRoutingView.as_view(), name="home"),

    re_path('logout/', views.UserLogoutView.as_view(http_method_names = ['get', 'post', 'options']), name='logout'),
    #re_path(r'^$', TemplateView.as_view(template_name='base.html'), name='home'),
    #re_path(r'^$', views.SilrecRoutingView.as_view(), name='home'),

    re_path(r'^internal/', views.InternalView.as_view(), name='internal'),
    re_path(r'^external/', views.ExternalView.as_view(), name='external'),
    re_path(r'^contact/', views.SilrecContactView.as_view(), name='contact'),
    re_path(r'^further_info/', views.SilrecFurtherInformationView.as_view(), name='further_info'),
    re_path(r'^history/proposal/(?P<pk>\d+)/$', proposal_history_views.ProposalHistoryCompareView.as_view(), name='proposal_history'),
    re_path(r'^history_jn/polygon/(?P<polygon_id>\d+)/$', journal_history_views.PolygonJournalHistoryView.as_view(), name='polygon_journal_history'),
    re_path(r'^mgt-commands/$', views.ManagementCommandsView.as_view(), name='mgt-commands'),

    re_path(
        r"^internal/proposal/(?P<pk>\d+)/$",
        views.InternalProposalView.as_view(),
        name="internal-proposal-detail",
    ),
    re_path(
        r"^api/application_statuses_dict$",
        proposal_api.GetApplicationStatusesDict.as_view(),
        name="get-application-statuses-dict",
    ),
    re_path(
        r"^api/combined_lookups/$",
        lookups_api.CombinedLkpView.as_view(),
        name="combined-lookups",
    ),

#    re_path(
#        r"^api/polygon_cohort_table(?P<pk>\d+)/$",
#        forest_blocks_api.PolygonCohortTableViewSet.as_view(),
#        name="polygon_cohort_table",
#    ),
    #router.register(r'polygon_cohort_table', forest_blocks_api.PolygonCohortTableViewSet, basename='polygon_cohort_table')

#    # Cohort detail page (served by Vue frontend)
#    re_path('cohorts/<int:cohort_id>/polygon/<int:polygon_id>/',
#         views.CohortDetailView.as_view(), name='cohort-detail'),
#
#    # Alternative URL pattern without polygon_id
#    re_path('cohorts/<int:cohort_id>/',
#         views.CohortDetailView.as_view(), name='cohort-detail-simple'),

    re_path(
        r"^api/test_operation_update/$",
        forest_blocks_api.TestOperationUpdate.as_view(),
        name="test-operation-update",
    ),

    re_path(r'^api/search_by_text/', proposal_api.SearchByTextView.as_view(), name='search_by_text'),
    re_path(r'^api/text_search_fields_by_model/$', proposal_api.TextSearchFieldsByModelView.as_view(), name='text_search_fields_by_model'),
    re_path(r'^api/text_search_available_models/$', proposal_api.TextSearchAvailableModelsView.as_view(), name='text_search_available_models'),

    re_path(r'^api/search_by_user/', users_api.SearchByUserView.as_view(), name='search_by_user'),

    re_path(
        r"^api/form_validation_rules/$",
        proposal_api.FormValidationRuleView.as_view(),
        name="form-validation-rules",
    ),

    re_path(
        r"^api/proposal/(?P<pk>\d+)/upload_shapefile/$",
        proposal_api.ShapefileUploadView.as_view(),
        name="upload-shapefile",
    ),

    re_path(
        r"^api/proposal/(?P<pk>\d+)/download_shapefile/$",
        proposal_api.DownloadShapefileView.as_view(),
        name="download-shapefile",
    ),

    re_path(
        r"^api/proposal/(?P<pk>\d+)/process_shapefile/$",
        proposal_api.ProcessShapefileView.as_view(),
        name="process-shapefile",
    ),

    re_path(
        r"^api/proposal/(?P<pk>\d+)/identify_slivers/$",
        proposal_api.IdentifySliversView.as_view(),
        name="identify-slivers",
    ),

    re_path(
        r"^api/proposal/(?P<pk>\d+)/save_sliver_decisions/$",
        proposal_api.SaveSliverDecisionsView.as_view(),
        name="save-sliver-decisions",
    ),

    re_path(
        r"^api/proposal/(?P<pk>\d+)/sliver_review/$",
        proposal_api.SliverReviewView.as_view(),
        name="sliver-review",
    ),

    re_path(
        r"^api/proposal/(?P<pk>\d+)/area_reconciliation/$",
        proposal_api.AreaReconciliationView.as_view(),
        name="area-reconciliation",
    ),

    re_path(
        r"^api/proposal/(?P<pk>\d+)/shapefile_report/$",
        proposal_api.ShapefileReportView.as_view(),
        name="shapefile-report",
    ),

    re_path(
        r"^api/export_polygon_shapefile/$",
        forest_blocks_api.ExportPolygonShapefileView.as_view(),
        name="export-polygon-shapefile",
    ),

    re_path(
        r"^api/proposal/(?P<pk>\d+)/delete_shapefile/$",
        proposal_api.DeleteShapefileView.as_view(),
        name="delete-shapefile",
    ),

    re_path(
        r"^api/proposal/(?P<pk>\d+)/revert_shapefile_processing/$",
        proposal_api.RevertShapefileProcessingView.as_view(),
        name="revert-shapefile-processing",
    ),

    re_path('api/merge-polygon/', proposal_api.MergePolygonView.as_view(), name='merge-polygon'),
    re_path(
        r"^api/proposal/(?P<pk>\d+)/save_merged_geometry/$",
        proposal_api.SaveMergedGeometryView.as_view(),
        name="save-merged-geometry",
    ),
    re_path('api/proposal/<int:pk>/save_cut_geometry/', proposal_api.SaveCutGeometryView.as_view(), name='save_cut_geometry'),

    re_path('api/debug-polygon-relations/', forest_blocks_api.DebugPolygonRelationsView.as_view(), name='debug-polygon-relations'),

    re_path(r'^api/bulk-update/preview/$', forest_blocks_api.BulkUpdatePreviewView.as_view(), name='bulk-update-preview'),
    re_path(r'^api/bulk-update/$', forest_blocks_api.BulkUpdateApplyView.as_view(), name='bulk-update'),
    re_path(r'^api/bulk-update/proposals/$', forest_blocks_api.BulkUpdateProposalListView.as_view(), name='bulk-update-proposals'),
    re_path(r'^api/bulk-update/polygons/$', forest_blocks_api.BulkUpdatePolygonListView.as_view(), name='bulk-update-polygons'),
    re_path(r'^api/bulk-update/export-template/$', forest_blocks_api.BulkUpdateExportTemplateView.as_view(), name='bulk-update-export-template'),
    re_path(r'^api/bulk-update/upload/$', forest_blocks_api.BulkUpdateUploadView.as_view(), name='bulk-update-upload'),
    re_path(r'^api/er-diagram/$', forest_blocks_api.ERDiagramView.as_view(), name='er-diagram'),

    re_path(r'^api/sql-query/history/$', SqlQueryHistoryClearView.as_view(), name='sql-query-history'),
    re_path(r'^api/sql-query/$', SqlQueryView.as_view(), name='sql-query'),
    re_path(r'^api/history/options/$', forest_blocks_api.HistoryOptionsView.as_view(), name='history-options'),
    re_path(r'^api/history/$', forest_blocks_api.HistoryListView.as_view(), name='history'),
    re_path(r'^api/version-history/(?P<model_name>[a-z]+)/(?P<pk>[^/]+)/diff/$', forest_blocks_api.VersionDiffView.as_view(), name='version-history-diff'),
    re_path(r'^api/version-history/(?P<model_name>[a-z]+)/(?P<pk>[^/]+)/$', forest_blocks_api.VersionHistoryView.as_view(), name='version-history'),

    re_path(
        r"^api/shapefile-processings/$",
        proposal_api.ShapefileProcessingListView.as_view(),
        name="shapefile-processings",
    ),
    re_path(
        r"^api/shapefile-processings/(?P<proposal_id>\d+)/$",
        proposal_api.ShapefileProcessingListView.as_view(),
        name="shapefile-processings-by-proposal",
    ),
]

if settings.ENABLE_DJANGO_LOGIN:
    urlpatterns.append(
        re_path(r"^ssologin/", LoginView.as_view(), name="ssologin")
    )

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

if settings.SHOW_DEBUG_TOOLBAR:
    from debug_toolbar.toolbar import debug_toolbar_urls

    urlpatterns = [
        *urlpatterns,
    ] + debug_toolbar_urls()

# DB dump management
urlpatterns += [
    re_path(r'^mgt-commands/db-dumps/$', DbDumpListView.as_view(), name='db-dump-list'),
    re_path(r'^mgt-commands/db-dumps/download/(?P<filename>.+)$', DbDumpDownloadView.as_view(), name='db-dump-download'),
    re_path(r'^mgt-commands/db-dumps/delete/(?P<filename>.+)$', DbDumpDeleteView.as_view(), name='db-dump-delete'),
]

# Docs
urlpatterns += [
    re_path(r'^docs/(?P<doc_name>.+)$', SilrecDocView.as_view(), name='silrec-doc'),
]

# Generated reports
urlpatterns += [
    re_path(r'^mgt-commands/generated-reports/$', GeneratedReportListView.as_view(), name='generated-report-list'),
    re_path(r'^mgt-commands/generated-reports/download/(?P<filename>.+)$', GeneratedReportDownloadView.as_view(), name='generated-report-download'),
    re_path(r'^mgt-commands/generated-reports/delete/(?P<filename>.+)$', GeneratedReportDeleteView.as_view(), name='generated-report-delete'),
]
