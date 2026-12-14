from collections import OrderedDict
from datetime import date, datetime, timedelta
from django.utils import timezone
import copy


from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Case, CharField, F, Func, IntegerField, Q, Value, When
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views.decorators.cache import cache_page
from django.http import HttpResponse
from django.db import connection
from django.core.exceptions import PermissionDenied
from django.apps import apps

from rest_framework.views import APIView
from rest_framework import serializers, status, views, viewsets
from rest_framework.decorators import action as detail_route
from rest_framework.decorators import action as list_route
from rest_framework.decorators import renderer_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework_datatables.pagination import DatatablesPageNumberPagination
from rest_framework_datatables.renderers import DatatablesRenderer
from rest_framework_datatables.filters import DatatablesFilterBackend
from rest_framework.throttling import UserRateThrottle

from reversion.models import Version

from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, AllowAny, IsAdminUser, BasePermission, SAFE_METHODS

import json
import pandas as pd

from silrec.components.proposals.models import Proposal
from silrec.components.forest_blocks.models import Operation


def _get_processing_lock_info(exclude_proposal_id=None):
    """
    Return (locked_by_proposal, locked_by_lodgement) tuple.

    If another proposal (not *exclude_proposal_id*) has
    processing_status='processing_shapefile', that proposal is
    holding the lock.  Returns (None, None) when no lock is held.
    """
    qs = Proposal.objects.filter(
        processing_status=Proposal.PROCESSING_STATUS_PROCESSING_SHAPEFILE
    )
    if exclude_proposal_id is not None:
        qs = qs.exclude(id=exclude_proposal_id)
    locked = qs.first()
    if locked is None:
        return None, None
    return locked.id, locked.lodgement_number or f'#{locked.id}'
from shapely import wkt
import io
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.platypus import Table, TableStyle
from reportlab.lib import colors

from silrec.components.proposals.models import (
    Proposal,
    ProposalType,
    SQLReport,
    TextSearchFieldDisplay,
    TextSearchModelConfig,
    ShapefileAttributeConfig,
    ShapefileDocument,
    ShapefileProcessing,
    FormValidationRule,
)

from silrec.components.main.models import (
    ApplicationType,
)

from silrec.components.main.process_document import (
    process_generic_document,
)

from silrec.components.main.utils import (
    validate_map_files,
    populate_gis_data,
)
from silrec.components.proposals.serializers import (
    ProposalSerializer,
    ListProposalMinimalSerializer,
    ListProposalSerializer,
    ProposalTypeSerializer,
    SQLReportSerializer,
    TextSearchRequestSerializer,
    TextSearchExportSerializer,
    TextSearchResultSerializer,
    TextSearchSimpleSerializer,
    TextSearchFieldDisplaySerializer,
    TextSearchModelConfigSerializer,
    ShapefileUploadSerializer,
    ShapefileProcessResultSerializer,
    ShapefileProcessRequestSerializer,
    ShapefileProcessingSerializer,
    FormValidationRuleSerializer,
)
from silrec.components.main.api import (
    UserActionLoggingViewset,
)
from silrec.utils.shapefile_silvers_merger import ShapefileSliversMerger
from silrec.components.main.decorators import basic_exception_handler

import logging
logger = logging.getLogger(__name__)


class GetApplicationTypeDict(views.APIView):
    renderer_classes = [JSONRenderer,]

    def get(self, request):
        types = ApplicationType.objects.filter(enabled=True)
        if types:
            serializers = ApplicationTypeSerializer(types, many=True)
            return Response(serializers.data)
        else:
            return Response({})


class GetApplicationStatusesDict(views.APIView):
    ''' http://localhost:8001/api/application_statuses_dict?for_filter=true
    '''
    renderer_classes = [
        JSONRenderer,
    ]

    def get(self, request, format=None):
        data = {}

        for_filter = request.query_params.get("for_filter", "")
        for_filter = True if for_filter == "true" else False

        if for_filter:
            application_statuses = [
                {"id": i[0], "text": i[1]} for i in Proposal.PROCESSING_STATUS_CHOICES
            ]

            return Response(application_statuses)
        else:
            internal_application_statuses = [
                {"code": i[0], "description": i[1]}
                for i in Proposal.PROCESSING_STATUS_CHOICES
            ]
            data["internal_statuses"] = internal_application_statuses

#            external_application_statuses = [
#                {"code": i[0], "description": i[1]}
#                for i in Proposal.PROCESSING_STATUS_CHOICES
#            ]
#            data["external_statuses"] = external_application_statuses

            return Response(data)


class GetProposalType(views.APIView):
    renderer_classes = [JSONRenderer,]

    def get(self, request):
        _type = ProposalType.objects.first()
        if _type:
            serializers = ProposalTypeSerializer(_type)
            return Response(serializers.data)
        else:
            return Response(
                {"error": "There is currently no proposal type."},
                status=status.HTTP_404_NOT_FOUND,
            )



#class ProposalFilterBackend(LedgerDatatablesFilterBackend):
class ProposalFilterBackend(DatatablesFilterBackend):
    """
    Custom filters
    """

    def filter_queryset(self, request, queryset, view):
        total_count = queryset.count()

        filter_lodged_from = request.GET.get("filter_lodged_from")
        filter_lodged_to = request.GET.get("filter_lodged_to")
        filter_application_type = (
            request.GET.get("filter_application_type")
            if request.GET.get("filter_application_type") != "all"
            else ""
        )
        filter_application_status = (
            request.GET.get("filter_application_status")
            if request.GET.get("filter_application_status") != "all"
            else ""
        )

        if queryset.model is Proposal:
            if filter_lodged_from:
                filter_lodged_from = datetime.strptime(filter_lodged_from, "%Y-%m-%d")
                queryset = queryset.filter(lodgement_date__gte=filter_lodged_from)
            if filter_lodged_to:
                filter_lodged_to = datetime.strptime(filter_lodged_to, "%Y-%m-%d")
                queryset = queryset.filter(lodgement_date__lte=filter_lodged_to)
            if filter_application_type:
                queryset = queryset.filter(application_type_id=filter_application_type)
            if filter_application_status:
                queryset = queryset.filter(processing_status=filter_application_status)

        ledger_lookup_fields = [
            "submitter",
        ]
        # Prevent the external user from searching for officers
#        if is_internal(request):
#            ledger_lookup_fields += ["assigned_officer", "assigned_approver"]

#        queryset = self.apply_request(
#            request,
#            queryset,
#            view,
#            ledger_lookup_fields=ledger_lookup_fields,
#        )

        setattr(view, "_datatables_filtered_count", queryset.count())
        setattr(view, "_datatables_total_count", total_count)

        return queryset


class ProposalRenderer(DatatablesRenderer):
    def render(self, data, accepted_media_type=None, renderer_context=None):
        if "view" in renderer_context and hasattr(
            renderer_context["view"], "_datatables_total_count"
        ):
            data["recordsTotal"] = renderer_context["view"]._datatables_total_count
        return super().render(data, accepted_media_type, renderer_context)


class ProposalPaginatedViewSet(viewsets.ReadOnlyModelViewSet):
    filter_backends = (ProposalFilterBackend,)
    pagination_class = DatatablesPageNumberPagination
    renderer_classes = (ProposalRenderer,)
    queryset = Proposal.objects.none()
    serializer_class = ListProposalSerializer
    page_size = 10

    def get_queryset(self):
        user = self.request.user

        qs = Proposal.objects.exclude(processing_status__in=[
                 Proposal.PROCESSING_STATUS_DISCARDED,
                 Proposal.PROCESSING_STATUS_TEMP,
             ])

        # Annotate locked flag so locked proposals sort first
        qs = qs.annotate(
            is_locked_order=Case(
                When(processing_status='processing_shapefile', then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        ).order_by('is_locked_order', '-lodgement_number')

        return qs

    def get_serializer_class(self):
#        email_user_id_assigned = self.request.query_params.get(
#            "email_user_id_assigned", None
#        )
#        if self.action == "list" and email_user_id_assigned:
#            return ListProposalReferralSerializer
        return super().get_serializer_class()

    def list(self, request, *args, **kwargs):
        ''' http://localhost:8001/api/proposal_paginated/?draw=1&length=10
        '''
        qs = self.get_queryset()

#        email_user_id_assigned = int(
#            request.query_params.get("email_user_id_assigned", "0")
#        )
#
#        if email_user_id_assigned:
#            qs = Proposal.objects.filter(
#                Q(
#                    referrals__in=Referral.objects.exclude(
#                        processing_status=Referral.PROCESSING_STATUS_RECALLED
#                    ).filter(referral=email_user_id_assigned)
#                ),
#                referrals__referral=email_user_id_assigned,
#            ).annotate(referral_processing_status=F("referrals__processing_status"))

        qs = self.filter_queryset(qs)

        self.paginator.page_size = qs.count()
        result_page = self.paginator.paginate_queryset(qs, request)
        serializer_class = self.get_serializer_class()
        serializer = serializer_class(
            result_page, context={"request": request}, many=True
        )

        return self.paginator.get_paginated_response(serializer.data)


class ProposalViewSet(UserActionLoggingViewset):
    ''' http://localhost:8001/api/proposal/1/  <-- calls retrieve()
    '''
    queryset = Proposal.objects.none()
    serializer_class = ProposalSerializer
    lookup_field = "id"

    def retrieve(self, request, *args, **kwargs):
        #import ipdb; ipdb.set_trace()
        instance = self.get_object()
        serializer = self.get_serializer(instance, context={"request": request})
        return Response(serializer.data)


#    def retrieve(self, request, *args, **kwargs):
#        instance = self.get_object()
#        return super().retrieve(request, *args, **kwargs)


    def get_queryset(self):
        #import ipdb; ipdb.set_trace()
        user = self.request.user
        return Proposal.objects.all()

    def get_serializer_class(self):
#        if is_internal(self.request):
#            return InternalProposalSerializer
        return ProposalSerializer

    @list_route(methods=["GET"], detail=False)
    def filter_list(self, request, *args, **kwargs):
        """Used by the internal/external dashboard filters"""
        #import ipdb; ipdb.set_trace()
        submitter_qs = (
            self.get_queryset()
            .filter(submitter__isnull=False)
            .distinct("submitter__email")
            .values_list(
                "submitter__first_name", "submitter__last_name", "submitter__email"
            )
        )
        submitters = [
            dict(email=i[2], search_term=f"{i[0]} {i[1]} ({i[2]})")
            for i in submitter_qs
        ]
        application_types = ApplicationType.objects.filter(visible=True).values_list(
            "name", flat=True
        )
        data = dict(
            submitters=submitters,
            application_types=application_types,
            approval_status_choices=[i[1] for i in Approval.STATUS_CHOICES],
        )
        return Response(data)

    @basic_exception_handler
    @transaction.atomic
    def create(self, request, *args, **kwargs):
        """Create a new proposal with default values"""
        try:
            from silrec.components.main.models import ApplicationType
            from silrec.components.proposals.models import ProposalType

            # Get default objects
            try:
                # Try to get or create default application type
                application_type, _ = ApplicationType.objects.get_or_create(
                    id=1,
                    defaults={'name': 'Default', 'visible': True}
                )
            except Exception as e:
                logger.error(f"Error with application type: {e}")
                # Try to get the first available application type
                application_type = ApplicationType.objects.first()
                if not application_type:
                    return Response(
                        {'error': 'No application type found in the system'},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )

            try:
                # Try to get or create default proposal type
                proposal_type, _ = ProposalType.objects.get_or_create(
                    id=1,
                    defaults={'code': 'new', 'description': 'New Proposal'}
                )
            except Exception as e:
                logger.error(f"Error with proposal type: {e}")
                # Try to get the first available proposal type
                proposal_type = ProposalType.objects.first()
                if not proposal_type:
                    return Response(
                        {'error': 'No proposal type found in the system'},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )

            # Create a new proposal with default values
            proposal = Proposal.objects.create(
                proposal_type=proposal_type,
                application_type=application_type,
                processing_status=Proposal.PROCESSING_STATUS_DRAFT,
                submitter=request.user.id,
                title=f"Proposal {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"  # Add a default title
            )

            # Ensure lodgement number is generated
            if not proposal.lodgement_number:
                proposal.lodgement_number = f'P{proposal.id:06d}'
                proposal.save()

            logger.info(f"New proposal created by user {request.user.id} with ID {proposal.id}")

            # Return the created proposal data
            serializer = self.get_serializer(proposal, context={"request": request})
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        except Exception as e:
            logger.error(f"Error creating new proposal: {str(e)}", exc_info=True)
            return Response(
                {'error': f'Error creating proposal: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=['post'])
    def transition_status(self, request, *args, **kwargs):
        """
        Transition proposal to a new status
        """
        proposal = self.get_object()
        target_status = request.data.get('target_status')
        comment = request.data.get('comment', '')

        if not target_status:
            return Response(
                {'error': 'target_status is required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            allowed, message = proposal.can_transition_to(target_status, request.user)
            if not allowed:
                return Response(
                    {'error': message},
                    status=status.HTTP_403_FORBIDDEN
                )

            # Define forward and backward transitions
            forward_transitions = {
                'with_operator': ['draft'],  # from draft to with_operator
                'with_reviewer': ['with_operator'],  # from with_operator to with_reviewer
                'review_completed': ['with_reviewer']  # from with_reviewer to review_completed
            }

            backward_transitions = {
                'draft': ['with_operator'],  # from with_operator to draft
                'with_operator': ['with_reviewer', 'review_completed'],  # from with_reviewer or review_completed to with_operator
                'with_reviewer': ['review_completed']  # from review_completed to with_reviewer
            }

            current_status = proposal.processing_status
            is_forward = False

            # Check if this is a forward transition
            if target_status in forward_transitions:
                if current_status in forward_transitions[target_status]:
                    is_forward = True

            # Clear the comment if moving forward
            if is_forward:
                proposal.latest_transition_comment = ''
                logger.info(f"Clearing comment for forward transition: {current_status} -> {target_status}")

            # Save the comment if provided (only for backward transitions)
            if comment and not is_forward:
                proposal.latest_transition_comment = comment

            # Perform the transition
            proposal.transition_to(target_status, request.user, comment if not is_forward else '')

            # Send email notification based on transition direction
            try:
                from silrec.components.proposals.email import (
                    send_submit_email_notification,
                    send_reviewer_email_notification,
                    send_review_completed_email_notification,
                    send_returned_email_notification,
                )
                prev_status = proposal.prev_processing_status
                new_status = proposal.processing_status

                if prev_status == 'processing_shapefile' and new_status == 'with_operator':
                    send_submit_email_notification(request, proposal)
                elif prev_status == 'with_operator' and new_status == 'with_reviewer':
                    send_reviewer_email_notification(request, proposal)
                elif prev_status == 'with_reviewer' and new_status == 'review_completed':
                    send_review_completed_email_notification(request, proposal)
                elif not is_forward:
                    send_returned_email_notification(request, proposal)
            except Exception as e:
                logger.error(f"Error sending transition email for proposal {proposal.id}: {str(e)}")

            # Return updated proposal
            serializer = self.get_serializer(proposal, context={"request": request})
            return Response({
                'success': True,
                'message': message,
                'proposal': serializer.data
            })

        except ValidationError as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            logger.error(f"Error transitioning proposal {proposal.id}: {str(e)}")
            return Response(
                {'error': f'Error transitioning proposal: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=['get', 'post'], url_path='workflow_options')
    def workflow_options(self, request, id=None):
        """
        Get available workflow actions for the current user (GET),
        or perform a transition (POST).
        POST expects: {'transition': 'to_operator'}
        """
        proposal = self.get_object()
        current_status = proposal.processing_status

        # Check global lock: another proposal in processing_shapefile blocks actions
        locked_by_id, locked_by_lodgement = _get_processing_lock_info(
            exclude_proposal_id=proposal.id
        )
        is_locked = locked_by_id is not None
        lock_msg = (
            f'Not permitted — locked by proposal {locked_by_lodgement}'
            if is_locked else ''
        )

        has_shapefile = bool(proposal.shapefile_json)
        has_processed = bool(
            proposal.geojson_data_processed or
            proposal.geojson_data_processed_iters
        )
        has_dump = hasattr(self, '_dump_file_exists') or self._check_dump_exists(proposal)

        # Define all possible actions with their enable/disable rules
        action_defs = {
            'upload_shapefile': {
                'label': 'Upload Shapefile',
                'enabled': current_status in ['draft'] and not is_locked,
                'reason': lock_msg if is_locked else ('' if current_status in ['draft'] else 'Upload only allowed in Draft status'),
            },
            'process_shapefile': {
                'label': 'Process Shapefile',
                'enabled': has_shapefile and current_status == 'draft' and not is_locked,
                'reason': lock_msg if is_locked
                    else ('' if has_shapefile and current_status == 'draft'
                    else ('' if has_shapefile else 'Upload a shapefile first'
                    if current_status != 'draft' else '')),
            },
            'revert': {
                'label': 'Revert',
                'enabled': current_status == 'processing_shapefile' and not is_locked,
                'reason': lock_msg if is_locked
                    else ('' if current_status == 'processing_shapefile' else 'Only available after processing'),
            },
            'keep': {
                'label': 'Keep',
                'enabled': current_status == 'processing_shapefile' and not is_locked,
                'reason': lock_msg if is_locked
                    else ('' if current_status == 'processing_shapefile' else 'Only available after processing'),
            },
        }

        # Define all possible transitions
        transition_options = {
            'draft': [
                {'key': 'to_processing_shapefile', 'label': 'Process Shapefile', 'target': 'processing_shapefile'},
            ],
            'processing_shapefile': [
                {'key': 'to_operator', 'label': 'Send to Operator', 'target': 'with_operator'},
                {'key': 'keep', 'label': 'Keep', 'target': 'with_operator'},
            ],
            'with_operator': [
                {'key': 'to_reviewer', 'label': 'Send to Reviewer', 'target': 'with_reviewer'},
                {'key': 'to_draft', 'label': 'Return to Draft', 'target': 'draft'}
            ],
            'with_reviewer': [
                {'key': 'to_review_completed', 'label': 'Send to Review Completed', 'target': 'review_completed'},
                {'key': 'to_operator', 'label': 'Return to Operator', 'target': 'with_operator'}
            ],
            'review_completed': [
                {'key': 'to_reviewer', 'label': 'Return to Reviewer', 'target': 'with_reviewer'}
            ]
        }

        if request.method == 'POST':
            transition_key = request.data.get('transition')

            # Lock check: if this is a locked action, reject it server-side
            if is_locked and transition_key in ('keep', 'to_processing_shapefile'):
                return Response({'error': lock_msg}, status=423)

            if not transition_key:
                return Response({'error': 'Transition key is required'}, status=400)

            target_status = None
            for opt in transition_options.get(current_status, []):
                if opt['key'] == transition_key:
                    target_status = opt['target']
                    break

            if not target_status:
                return Response(
                    {'error': f'Invalid transition "{transition_key}" from status "{current_status}"'},
                    status=400
                )

            allowed, message = proposal.can_transition_to(target_status, request.user)
            if not allowed:
                return Response({'error': message}, status=403)

            proposal.transition_to(target_status, request.user)
            proposal.save()

            # After Keep: write shapefile attributes to DB tables per target_db_field config
            if current_status == 'processing_shapefile' and target_status == 'with_operator':
                try:
                    from silrec.components.proposals.service import write_shapefile_attributes_to_db
                    write_shapefile_attributes_to_db(proposal)
                except Exception as e:
                    logger.error(
                        f"Error writing shapefile attributes to DB for proposal {proposal.id}: {str(e)}",
                        exc_info=True
                    )

            # Send email for keep transition (processing_shapefile -> with_operator)
            try:
                from silrec.components.proposals.email import send_submit_email_notification
                if current_status == 'processing_shapefile' and target_status == 'with_operator':
                    send_submit_email_notification(request, proposal)
            except Exception as e:
                logger.error(f"Error sending keep/transition email for proposal {proposal.id}: {str(e)}")

            serializer = self.get_serializer(proposal)
            return Response({
                'success': True,
                'message': message,
                'proposal': serializer.data,
            })

        # GET: build available transitions
        available = []
        for option in transition_options.get(current_status, []):
            allowed, message = proposal.can_transition_to(option['target'], request.user)
            if allowed:
                available.append({
                    **option,
                    'message': message
                })

        return Response({
            'current_status': current_status,
            'has_shapefile': has_shapefile,
            'has_processed': has_processed,
            'has_dump': has_dump,
            'revert_method': 'savepoint' if settings.REVERT_SAVEPOINT else 'pgdump',
            'is_locked': is_locked,
            'locked_by_lodgement': locked_by_lodgement if is_locked else None,
            'actions': action_defs,
            'available_transitions': available,
        })

    def _check_dump_exists(self, proposal):
        """Check if a restore point exists for this proposal.

        In savepoint mode: check if baseline backup tables exist in the DB.
        In pgdump mode: check if a .dump file exists on disk.
        """
        from django.conf import settings as dj_settings
        if dj_settings.REVERT_SAVEPOINT:
            from django.db import connection
            with connection.cursor() as c:
                c.execute("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables
                        WHERE table_schema = 'silrec'
                          AND table_name = 'baseline_polygon'
                    )
                """)
                return c.fetchone()[0]

        import os
        processing_store = getattr(settings, 'SHAPEFILE_PROCESSING_STORE', 'protected_media/shapefile_processing')
        dump_dir = os.path.join(settings.BASE_DIR, processing_store)
        if not os.path.isdir(dump_dir):
            return False
        for f in os.listdir(dump_dir):
            if f.startswith(f'silrec_proposal_{proposal.id}_') and f.endswith('.dump'):
                return True
        return False

#    @detail_route(methods=["GET"], detail=True)
#    def compare_list(self, request, *args, **kwargs):
#        """Returns the reversion-compare urls --> list"""
#        current_revision_id = (
#            Version.objects.get_for_object(self.get_object()).first().revision_id
#        )
#        versions = (
#            Version.objects.get_for_object(self.get_object())
#            .select_related("revision__user")
#            .filter(
#                Q(revision__comment__icontains="status")
#                | Q(revision_id=current_revision_id)
#            )
#        )
#        version_ids = [i.id for i in versions]
#        urls = [
#            f"?version_id2={version_ids[0]}&version_id1={version_ids[i + 1]}"
#            for i in range(len(version_ids) - 1)
#        ]
#        return Response(urls)

#    @detail_route(methods=["POST"], detail=True)
#    @renderer_classes((JSONRenderer,))
#    @basic_exception_handler
#    def process_shapefile_document(self, request, *args, **kwargs):
#        instance = self.get_object()
#        returned_data = process_generic_document(
#            request, instance, document_type="shapefile_document"
#        )
#        if returned_data:
#            return Response(returned_data)
#        else:
#            return Response()

    def list(self, request, *args, **kwargs):
        ''' http://localhost:8001/api/proposal/
        '''
        proposals = self.get_queryset()

        statuses = list(map(lambda x: x[0], Proposal.PROCESSING_STATUS_CHOICES))
        types = list(map(lambda x: x[0], ApplicationType.APPLICATION_TYPES))
        type = request.query_params.get("type", "")
        status = request.query_params.get("status", "")
        if status in statuses and type in types:
            # both status and type exists
            proposals = proposals.filter(
                Q(processing_status=status) & Q(application_type__name=type)
            )
        #serializer = ListProposalMinimalSerializer(
        serializer = ListProposalSerializer(
            proposals, context={"request": request}, many=True
        )
        return Response(serializer.data)

    @list_route(methods=["GET"], detail=False)
    def list_for_map(self, request, *args, **kwargs):
        """Returns the proposals for the map"""
        #import ipdb; ipdb.set_trace()
        proposal_ids = [
            int(id)
            for id in request.query_params.get("proposal_ids", "").split(",")
            if id.lstrip("-").isnumeric()
        ]
        application_type = request.query_params.get("application_type", None)
        processing_status = request.query_params.get("processing_status", None)

        cache_key = settings.CACHE_KEY_MAP_PROPOSALS
        qs = cache.get(cache_key)
        if qs is None:
            qs = (
                self.get_queryset()
                .exclude(proposalgeometry__isnull=True)
                .prefetch_related("proposalgeometry")
            )
            cache.set(cache_key, qs, settings.CACHE_TIMEOUT_2_HOURS)

        if len(proposal_ids) > 0:
            qs = qs.filter(id__in=proposal_ids)

        if (
            application_type
            and application_type.isnumeric()
            and int(application_type) > 0
        ):
            qs = qs.filter(application_type_id=application_type)

        if processing_status:
            qs = qs.filter(processing_status=processing_status)

        serializer = ListProposalMinimalSerializer(
            qs, context={"request": request}, many=True
        )
        return Response(serializer.data)

    @detail_route(methods=["post"], detail=True)
    @renderer_classes((JSONRenderer,))
    @basic_exception_handler
    def validate_map_files(self, request, *args, **kwargs):
        instance = self.get_object()
        valid_geometry_saved = validate_map_files(request, instance)
        #import ipdb;ipdb.set_trace()
        instance.save()
        if valid_geometry_saved:
            populate_gis_data(instance, "proposalgeometry")
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    @detail_route(methods=["POST"], detail=True)
    @renderer_classes((JSONRenderer,))
    @basic_exception_handler
    def process_shapefile_document(self, request, *args, **kwargs):
        #import ipdb; ipdb.set_trace()
        instance = self.get_object()
        returned_data = process_generic_document(
            request, instance, document_type="shapefile_document"
        )
        if returned_data:
            return Response(returned_data)
        else:
            return Response()



#    @detail_route(methods=["GET"], detail=True)
#    @basic_exception_handler
#    def action_log(self, request, *args, **kwargs):
#        #import ipdb; ipdb.set_trace()
#        instance = self.get_object()
#        qs = instance.action_logs.all()
#        serializer = ProposalUserActionSerializer(qs, many=True)
#        return Response(serializer.data)
#
#    @detail_route(methods=["GET"], detail=True)
#    @basic_exception_handler
#    def comms_log(self, request, *args, **kwargs):
#        instance = self.get_object()
#        qs = instance.comms_logs.all()
#        serializer = ProposalLogEntrySerializer(qs, many=True)
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @renderer_classes((JSONRenderer,))
#    @basic_exception_handler
#    def add_comms_log(self, request, *args, **kwargs):
#        with transaction.atomic():
#            instance = self.get_object()
#            mutable = request.data._mutable
#            request.data._mutable = True
#            request.data["proposal"] = f"{instance.id}"
#            request.data["staff"] = f"{request.user.id}"
#            request.data._mutable = mutable
#            serializer = ProposalLogEntrySerializer(data=request.data)
#            serializer.is_valid(raise_exception=True)
#            comms = serializer.save()
#
#            # Save the files
#            for f in request.FILES.getlist("files"):
#                document = comms.documents.create()
#                document.name = str(f)
#                document._file = f
#                document.save()
#
#            return Response(serializer.data)
#
#    @detail_route(methods=["GET"], detail=True)
#    @basic_exception_handler
#    def revision_version(self, request, *args, **kwargs):
#        """
#        Returns the version of this model at `revision_id`
#        """
#
#        # The django reversion revision id to return the model for
#        revision_id = request.query_params.get("revision_id", None)
#        # The model instance
#        instance = self.get_object()
#        # This model's class
#        model_class = instance.__class__
#        # The serializer to apply
#        serializer_class = self.get_serializer_class()
#        if not revision_id:
#            logger.warning(
#                f"Request does not contain revision_id. Returning {model_class.__name__}"
#            )
#            serializer = serializer_class(instance, context={"request": request})
#            return Response(serializer.data)
#
#        try:
#            # This model's version for `revision_id`
#            version = self.get_object().revision_version(revision_id)
#        except IndexError:
#            raise serializers.ValidationError(f"Revision {revision_id} does not exist")
#
#        version.revision.version_set.all()
#
#        # An instance of the model version
#        instance = model_class(**version.field_dict)
#        # Serialize the instance
#        serializer = serializer_class(instance, context={"request": request})
#
#        # Feature collection to return as proposal's proposalgeometry property
#        geometry_data = {"type": "FeatureCollection", "features": []}
#        # Build geometry data structure containing only the geometry versions at `revision_id`
#        proposalgeometries = instance.proposalgeometry.all()
#        for geometry in proposalgeometries:
#            # Get associated proposal geometry at the time of `revision_id`
#            pg_versions = (
#                Version.objects.get_for_object(geometry)
#                .filter(Q(revision_id__lte=revision_id))
#                .order_by("-revision__date_created")
#            )
#            pg_version = pg_versions.first()
#            if not pg_version:
#                # Geometry might not have existed back then
#                continue
#            # Build a proposal geometry instance from the version
#            proposalgeometry = ProposalGeometry(**pg_version.field_dict)
#            pg_serializer = ProposalGeometrySerializer(
#                proposalgeometry, context={"request": request}
#            )
#            # Append the geometry to the feature collection
#            geometry_data["features"].append(pg_serializer.data)
#
#        revision_data = serializer.data.copy()
#        revision_data["proposalgeometry"] = OrderedDict(geometry_data)
#
#        return Response(revision_data)
#
#    @list_route(methods=["GET"], detail=False)
#    def user_list(self, request, *args, **kwargs):
#        qs = self.get_queryset().exclude(processing_status="discarded")
#        serializer = ListProposalSerializer(qs, context={"request": request}, many=True)
#        return Response(serializer.data)
#
#    @list_route(methods=["GET"], detail=False)
#    def user_list_paginated(self, request, *args, **kwargs):
#        """
#        Placing Paginator class here (instead of settings.py) allows specific method for desired behaviour),
#        otherwise all serializers will use the default pagination class
#
#        https://stackoverflow.com/questions/29128225/django-rest-framework-3-1-breaks-pagination-paginationserializer
#        """
#        proposals = self.get_queryset().exclude(processing_status="discarded")
#        paginator = DatatablesPageNumberPagination()
#        paginator.page_size = proposals.count()
#        result_page = paginator.paginate_queryset(proposals, request)
#        serializer = ListProposalSerializer(
#            result_page, context={"request": request}, many=True
#        )
#        return paginator.get_paginated_response(serializer.data)
#
#    @list_route(methods=["GET"], detail=False)
#    def list_paginated(self, request, *args, **kwargs):
#        """
#        Placing Paginator class here (instead of settings.py) allows specific method for desired behaviour),
#        otherwise all serializers will use the default pagination class
#
#        https://stackoverflow.com/questions/29128225/django-rest-framework-3-1-breaks-pagination-paginationserializer
#        """
#        proposals = self.get_queryset()
#        paginator = DatatablesPageNumberPagination()
#        paginator.page_size = proposals.count()
#        result_page = paginator.paginate_queryset(proposals, request)
#        serializer = ListProposalSerializer(
#            result_page, context={"request": request}, many=True
#        )
#        return paginator.get_paginated_response(serializer.data)
#
#    @detail_route(methods=["GET", "POST"], detail=True)
#    def internal_proposal(self, request, *args, **kwargs):
#        instance = self.get_object()
#        serializer = InternalProposalSerializer(instance, context={"request": request})
#        #import ipdb; ipdb.set_trace()
#        return Response(serializer.data)
#
#    @detail_route(methods=["post"], detail=True)
#    @renderer_classes((JSONRenderer,))
#    @basic_exception_handler
#    def submit(self, request, *args, **kwargs):
#        instance = self.get_object()
#        save_proponent_data(instance, request, self)
#        instance = proposal_submit(instance, request)
#        serializer = self.get_serializer(instance)
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @renderer_classes((JSONRenderer,))
#    @basic_exception_handler
#    def validate_map_files(self, request, *args, **kwargs):
#        instance = self.get_object()
#        valid_geometry_saved = validate_map_files(request, instance)
#        instance.save()
#        if valid_geometry_saved:
#            populate_gis_data(instance, "proposalgeometry")
#        serializer = self.get_serializer(instance)
#        return Response(serializer.data)
#
#    @detail_route(methods=["GET"], detail=True)
#    @basic_exception_handler
#    def assign_request_user(self, request, *args, **kwargs):
#        instance = self.get_object()
#        instance.assign_officer(request, request.user)
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @basic_exception_handler
#    def assign_to(self, request, *args, **kwargs):
#        instance = self.get_object()
#        user_id = request.data.get("operator_id", None)
#        user = None
#        if not user_id:
#            raise serializers.ValidationError("An assessor id is required")
#        try:
#            user = EmailUser.objects.get(id=user_id)
#        except EmailUser.DoesNotExist:
#            raise serializers.ValidationError(
#                "A user with the id passed in does not exist"
#            )
#        instance.assign_officer(request, user)
#        # serializer = InternalProposalSerializer(instance,context={'request':request})
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["GET"], detail=True)
#    @basic_exception_handler
#    def unassign(self, request, *args, **kwargs):
#        instance = self.get_object()
#        instance.unassign(request)
#        # serializer = InternalProposalSerializer(instance,context={'request':request})
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["PATCH"], detail=True)
#    @basic_exception_handler
#    def back_to_operator(self, request, *args, **kwargs):
#        instance = self.get_object()
#        instance.processing_status = Proposal.PROCESSING_STATUS_WITH_OPERATOR
#        # Reset fields related to the propose approve / decline so that the assessor must
#        # make a new proposal to approve or deline (since the last one was rejected)
#        instance.proposed_decline_status = False
#        instance.proposed_issuance_approval = None
#        instance.save()
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @basic_exception_handler
#    def switch_status(self, request, *args, **kwargs):
#        instance = self.get_object()
#        status = request.data.get("status")
#        approver_comment = request.data.get("approver_comment")
#        if not status:
#            raise serializers.ValidationError("Status is required")
#        else:
#            if status not in [
#                Proposal.PROCESSING_STATUS_WITH_OPERATOR,
#                Proposal.PROCESSING_STATUS_WITH_OPERATOR_CONDITIONS,
#                Proposal.PROCESSING_STATUS_WITH_APPROVER,
#                Proposal.PROCESSING_STATUS_WITH_REFERRAL,
#            ]:
#                raise serializers.ValidationError("The status provided is not allowed")
#        instance.move_to_status(request, status, approver_comment)
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @basic_exception_handler
#    def reissue_approval(self, request, *args, **kwargs):
#        instance = self.get_object()
#        if not is_operator(request):
#            raise PermissionDenied(
#                "Assessor permissions are required to reissue approval"
#            )
#
#        instance.reissue_approval()
#        instance.log_user_action(
#            ProposalUserAction.ACTION_REISSUE_APPROVAL.format(instance.id), request
#        )
#        serializer = InternalProposalSerializer(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @basic_exception_handler
#    def renew_approval(self, request, *args, **kwargs):
#        instance = self.get_object()
#        instance = instance.renew_approval(request)
#        serializer = SaveProposalSerializer(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["GET"], detail=True)
#    @basic_exception_handler
#    def amend_approval(self, request, *args, **kwargs):
#        instance = self.get_object()
#        error_msg = _("Not allowed to amend this approval.")
#
#        if not is_customer(request):
#            raise serializers.ValidationError(error_msg, code="invalid")
#
#        proposals = Proposal.get_proposals_for_emailuser(request.user.id)
#        if not proposals.filter(id=instance.id).exists():
#            raise serializers.ValidationError(error_msg, code="invalid")
#
#        instance = instance.amend_approval(request)
#        serializer = SaveProposalSerializer(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @basic_exception_handler
#    @detail_route(methods=["POST"], detail=True)
#    # store comments, deficiencies, etc
#    def internal_save(self, request, *args, **kwargs):
#        instance = self.get_object()
#        # Was previously InternalSaveProposalSerializer however no such serializer exists
#        serializer = SaveProposalSerializer(instance, data=request.data)
#        serializer.is_valid(raise_exception=True)
#        save_site_name(instance, request.data["site_name"])
#        serializer.save()
#
#        save_assessor_data(instance, request, self)
#
#        # serializer_class = self.get_serializer_class()
#        # serializer = serializer_class(instance, context={"request": request})
#        # return Response(serializer.data)
#        return Response()
#
#    @basic_exception_handler
#    @detail_route(methods=["POST"], detail=True)
#    def proposed_approval(self, request, *args, **kwargs):
#        instance = self.get_object()
#        approval_type = request.data.get("approval_type", None)
#        if not approval_type:
#            serializer = ProposedApprovalROISerializer(data=request.data)
#        else:
#            serializer = ProposedApprovalSerializer(data=request.data)
#        serializer.is_valid(raise_exception=True)
#        instance.proposed_approval(request, request.data)
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @basic_exception_handler
#    @detail_route(methods=["POST"], detail=True)
#    def final_approval(self, request, *args, **kwargs):
#        instance = self.get_object()
#        approval_type = request.data.get("approval_type", None)
#        if not approval_type:
#            serializer = ProposedApprovalROISerializer(data=request.data)
#        else:
#            serializer = ProposedApprovalSerializer(data=request.data)
#        serializer.is_valid(raise_exception=True)
#        instance.final_approval(request, request.data)
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @basic_exception_handler
#    def proposed_decline(self, request, *args, **kwargs):
#        instance = self.get_object()
#        instance.proposed_decline(request, request.data)
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["PATCH"], detail=True)
#    @basic_exception_handler
#    def final_decline(self, request, *args, **kwargs):
#        instance = self.get_object()
#        serializer = ProposalDeclineSerializer(instance.proposaldeclineddetails)
#        instance.final_decline(request, serializer.data)
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @renderer_classes((JSONRenderer,))
#    @basic_exception_handler
#    def draft(self, request, *args, **kwargs):
#        instance = self.get_object()
#        save_proponent_data(instance, request, self)
#        # return redirect(reverse('external'))
#        serializer = self.get_serializer(instance)
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @renderer_classes((JSONRenderer,))
#    @basic_exception_handler
#    def complete_referral(self, request, *args, **kwargs):
#        instance = self.get_object()
#        referee_id = request.data.get("referee_id", None)
#        if not referee_id:
#            raise serializers.ValidationError(
#                _("referee_id is required"), code="required"
#            )
#
#        if not instance.referrals.filter(referral=referee_id).exists():
#            msg = _(
#                f"There is no referral for application: {instance.lodgement_number} "
#                f"and referee (email user): {referee_id}"
#            )
#            raise serializers.ValidationError(msg, code="invalid")
#
#        save_referral_data(instance, request)
#
#        referral = instance.referrals.get(referral=referee_id)
#        referral.complete(request)
#
#        serializer = self.get_serializer(instance)
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @renderer_classes((JSONRenderer,))
#    @basic_exception_handler
#    def referral_save(self, request, *args, **kwargs):
#        instance = self.get_object()
#        save_referral_data(instance, request)
#
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @detail_route(methods=["POST"], detail=True)
#    @renderer_classes((JSONRenderer,))
#    @basic_exception_handler
#    def operator_save(self, request, *args, **kwargs):
#        instance = self.get_object()
#        save_assessor_data(instance, request, self)
#
#        serializer_class = self.get_serializer_class()
#        serializer = serializer_class(instance, context={"request": request})
#        return Response(serializer.data)
#
#    @basic_exception_handler
#    @transaction.atomic
#    def create(self, request, *args, **kwargs):
#        application_type_str = request.data.get("application_type", {}).get("code")
#        application_type = ApplicationType.objects.get(name=application_type_str)
#        proposal_type = ProposalType.objects.get(code=ProposalType.PROPOSAL_TYPE_NEW)
#
#        data = {
#            "applicant": (request.user.id),
#            "application_type_id": application_type.id,
#            "proposal_type_id": proposal_type.id,
#        }
#
#        serializer = CreateProposalSerializer(data=data)
#        serializer.is_valid(raise_exception=True)
#        instance = serializer.save()
#
#        make_proposal_applicant_ready(instance, request.user)
#
#        serializer = SaveProposalSerializer(instance)
#        return Response(serializer.data)
#
#    @basic_exception_handler
#    def update(self, request, *args, **kwargs):
#        instance = self.get_object()
#        serializer = SaveProposalSerializer(instance, data=request.data)
#        serializer.is_valid(raise_exception=True)
#        self.perform_update(serializer)
#        return Response(serializer.data)
#
#    @detail_route(methods=["patch"], detail=True)
#    @basic_exception_handler
#    def discard(self, request, *args, **kwargs):
#        instance = self.get_object()
#        if not instance.can_discard(request):
#            raise serializers.ValidationError("Not allowed to discard this proposal.")
#
#        serializer = SaveProposalSerializer(
#            instance,
#            {
#                "processing_status": Proposal.PROCESSING_STATUS_DISCARDED,
#                "previous_application": None,
#            },
#            partial=True,
#        )
#        serializer.is_valid(raise_exception=True)
#        self.perform_update(serializer)
#
#        return Response(
#            ProposalSerializer(instance, context={"request": request}).data,
#            status=status.HTTP_200_OK,
#        )
#
#    @detail_route(methods=["GET"], detail=True)
#    @basic_exception_handler
#    def get_related_items(self, request, *args, **kwargs):
#        instance = self.get_object()
#        related_items = instance.get_related_items()
#        serializer = RelatedItemsSerializer(related_items, many=True)
#        return Response(serializer.data)
#
#    @detail_route(
#        methods=["GET"],
#        detail=True,
#        renderer_classes=[DatatablesRenderer],
#        pagination_class=DatatablesPageNumberPagination,
#    )
#    def related_items(self, request, *args, **kwargs):
#        """Uses union to combine a queryset of multiple different model types
#        and uses a generic related item serializer to return the data"""
#        instance = self.get_object()
#        proposals_queryset = (
#            Proposal.objects.filter(
#                Q(generated_proposal=instance) | Q(originating_proposal=instance)
#            )
#            .annotate(
#                description=F("processing_status"),
#                type=Value("proposal", output_field=CharField()),
#            )
#            .values("id", "lodgement_number", "description", "type")
#        )
#        competitive_process_queryset = (
#            CompetitiveProcess.objects.filter(
#                id__in=[
#                    instance.generated_competitive_process_id,
#                    instance.originating_competitive_process_id,
#                ]
#            )
#            .annotate(
#                description=F("status"),
#                type=Value("competitiveprocess", output_field=CharField()),
#            )
#            .values("id", "lodgement_number", "description", "type")
#        )
#        approval_queryset = (
#            Approval.objects.filter(id=instance.approval_id)
#            .annotate(
#                description=Func(
#                    F("expiry_date"),
#                    Value("DD/MM/YYYY"),
#                    function="to_char",
#                    output_field=CharField(),
#                ),
#                type=Value("approval", output_field=CharField()),
#            )
#            .values("id", "lodgement_number", "description", "type")
#        )
#        queryset = proposals_queryset.union(
#            competitive_process_queryset, approval_queryset
#        ).order_by("lodgement_number")
#        serializer = RelatedItemSerializer(queryset, many=True)
#        data = {}
#        # Add the fields that the datatables renderer expects
#        data["data"] = serializer.data
#        data["recordsFiltered"] = queryset.count()
#        data["recordsTotal"] = queryset.count()
#        return Response(data=data)
#
#    @detail_route(methods=["POST"], detail=True)
#    def preview_document(self, request, *args, **kwargs):
#        instance = self.get_object()
#        try:
#            document = instance.preview_document(request, request.data)
#        except NotImplementedError as e:
#            e.args[0]
#            raise serializers.ValidationError(e.args[0])
#
#        return Response({document})


#class SearchReferenceView(views.APIView):
#    renderer_classes = [
#        JSONRenderer,
#    ]
#
#    def get(self, request, format=None):
#        search_term = request.GET.get("term", "")
#        proposals = Proposal.objects.filter(
#            Q(lodgement_number__icontains=search_term)
#            | Q(original_leaselicence_number__icontains=search_term)
#        )[:4]
#        proposal_results = [
#            {
#                "id": proposal.id,
#                "text": f"{ proposal.lodgement_number }"
#                + f" - { proposal.application_type.name_display }"
#                + f" - { proposal.proposal_type.description } [Proposal]",
#                "redirect_url": reverse(
#                    "internal-proposal-detail", kwargs={"pk": proposal.id}
#                ),
#            }
#            for proposal in proposals
#        ]
#        approvals = Approval.objects.filter(
#            Q(lodgement_number__icontains=search_term)
#            | Q(original_leaselicence_number__icontains=search_term)
#        )[:4]
#        approval_results = [
#            {
#                "id": approval.id,
#                "text": f"{ approval.lodgement_number } [Approval]",
#                "redirect_url": reverse(
#                    "internal-approval-detail", kwargs={"pk": approval.id}
#                ),
#            }
#            for approval in approvals
#        ]
#        compliances = Compliance.objects.filter(
#            lodgement_number__icontains=search_term
#        )[:4]
#        compliance_results = [
#            {
#                "id": compliance.id,
#                "text": f"{ compliance.lodgement_number } [Compliance]",
#                "redirect_url": reverse(
#                    "internal-compliance-detail",
#                    kwargs={"pk": compliance.id},
#                ),
#            }
#            for compliance in compliances
#        ]
#        data_transform = proposal_results + approval_results + compliance_results
#
#        return Response({"results": data_transform})


class SQLReportViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for SQL Reports"""
    queryset = SQLReport.objects.filter(is_active=True)
    serializer_class = SQLReportSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Filter reports by user permissions"""
        qs = super().get_queryset()
        user = self.request.user

        if user.is_superuser:
            return qs

        # Filter by allowed groups
        user_groups = user.groups.all()
        return qs.filter(
            Q(allowed_groups__in=user_groups) |
            Q(allowed_groups__isnull=True)
        ).distinct()

    @action(detail=False, methods=['get'])
    def list_reports(self, request):
        """Get list of available reports with metadata"""
        reports = self.get_queryset()
        data = []

        for report in reports:
            data.append({
                'id': report.id,
                'name': report.name,
                'description': report.description,
                'report_type': report.report_type,
                'export_formats': report.export_formats,
                'parameters': [
                    {
                        'name': clause['parameter_name'],
                        'label': clause['label'],
                        'field_type': clause['field_type'],
                        'required': clause.get('required', False),
                        'default_value': clause.get('default_value'),
                        'options': report.get_parameter_options(clause['parameter_name'])
                    }
                    for clause in report.where_clauses
                ]
            })

        return Response(data)

    @action(detail=True, methods=['post'])
    def execute(self, request, pk=None):
        """Execute a report with parameters"""
        report = self.get_object()

        # Check permissions
        if not self.has_report_permission(request.user, report):
            raise PermissionDenied("You don't have permission to run this report")

        # Get parameters from request
        parameters = request.data.get('parameters', {})

        # Handle array parameters from frontend
        processed_parameters = {}
        for key, value in parameters.items():
            if isinstance(value, list):
                # Filter out empty strings and None values
                filtered_values = [v for v in value if v is not None and v != '']
                if filtered_values:
                    processed_parameters[key] = filtered_values
            elif value is not None and value != '':
                processed_parameters[key] = value

        custom_clauses = request.data.get('custom_clauses', [])
        export_format = request.data.get('export_format', 'excel')

        logger.info(f"Processed parameters: {processed_parameters}")
        logger.info(f"Custom clauses: {custom_clauses}")

        # Validate export format
        if export_format not in report.export_formats:
            return Response(
                {'error': f'Export format {export_format} not allowed for this report'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Generate SQL
        try:
            # First get the base SQL from report
            sql, params = report.get_full_sql(processed_parameters)

            # Add custom clauses if provided
            if custom_clauses:
                sql = self._add_custom_clauses(sql, custom_clauses, params)

            logger.info(f"Final SQL: {sql}")
            logger.info(f"Final params: {params}")

            # Execute query
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            # Convert to DataFrame for easier export
            df = pd.DataFrame(rows, columns=columns)
            print(df.iloc[0])

            # Save a copy to the generated reports directory
            body = None
            ext = None

            # Export based on format
            if export_format == 'excel':
                body = self._build_excel(df)
                ext = 'xlsx'
            elif export_format == 'csv':
                body = self._build_csv(df)
                ext = 'csv'
            elif export_format == 'pdf':
                body = self._build_pdf(df, report.name, processed_parameters)
                ext = 'pdf'
            elif export_format == 'shapefile':
                body = self._build_shapefile(df)
                ext = 'shz'
            else:
                data = df.to_dict('records')
                return Response({
                    'report_name': report.name,
                    'parameters': processed_parameters,
                    'custom_clauses': custom_clauses,
                    'sql': sql,
                    'data': data,
                    'columns': columns,
                    'row_count': len(rows)
                })

            if body is not None:
                import re as _re
                date_str = datetime.now().strftime('%Y%m%d_%H%M%S')
                safe_name = _re.sub(r'[^\w-]', '_', report.name).strip('_')
                username = request.user.email if request.user.is_authenticated and request.user.email else (request.user.username if request.user.is_authenticated else 'anonymous')
                download_filename = f'{safe_name}_{date_str}.{ext}'
                self._save_generated_report(body, ext, download_filename, username)

            # Return the file as a download response
            content_types = {
                'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                'csv': 'text/csv',
                'pdf': 'application/pdf',
                'shz': 'application/octet-stream',
            }
            filename = f'{report.name}.{ext}'
            response = HttpResponse(body, content_type=content_types.get(ext, 'application/octet-stream'))
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response

        except Exception as e:
            logger.error(f"Error executing report: {str(e)}")
            import traceback
            traceback.print_exc()
            return Response(
                {'error': f'Error executing report: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def _add_custom_clauses(self, sql, custom_clauses, params):
        """Add custom WHERE clauses to SQL query"""
        if not custom_clauses:
            return sql

        # Filter out empty clauses
        valid_clauses = [
            clause for clause in custom_clauses
            if clause.get('field') and clause.get('value') and str(clause.get('value')).strip()
        ]

        if not valid_clauses:
            return sql

        # Convert SQL to uppercase for case-insensitive search
        sql_upper = sql.upper()

        # Check if WHERE already exists
        if "WHERE" in sql_upper:
            # Find WHERE position
            where_pos = sql_upper.find("WHERE")

            # Extract the part after WHERE
            after_where = sql[where_pos + 5:]  # +5 for "WHERE"

            # Get existing conditions
            # Find the next GROUP BY, ORDER BY, or end of string
            group_by_pos = after_where.upper().find("GROUP BY")
            order_by_pos = after_where.upper().find("ORDER BY")

            end_pos = len(after_where)
            if group_by_pos != -1:
                end_pos = group_by_pos
            elif order_by_pos != -1:
                end_pos = order_by_pos

            existing_conditions = after_where[:end_pos].strip()
            after_conditions = after_where[end_pos:] if end_pos < len(after_where) else ""

            # Build new conditions with custom clauses
            new_conditions = existing_conditions

            for clause in valid_clauses:
                field = clause.get('field', '').strip()
                operator = clause.get('operator', '=').strip().upper()
                value = clause.get('value', '').strip()
                condition = clause.get('condition', 'AND').strip().upper()

                # Add the custom clause
                if operator == 'LIKE':
                    new_conditions += f" {condition} {field} ILIKE %s"
                    params.append(f"%{value}%")
                elif operator == 'NOT LIKE':
                    new_conditions += f" {condition} {field} NOT ILIKE %s"
                    params.append(f"%{value}%")
                elif operator == 'IN':
                    # Handle IN operator (expects comma-separated values)
                    values = [v.strip() for v in str(value).split(',')]
                    placeholders = ','.join(['%s'] * len(values))
                    new_conditions += f" {condition} {field} IN ({placeholders})"
                    params.extend(values)
                elif operator in ['IS NULL', 'IS NOT NULL']:
                    new_conditions += f" {condition} {field} {operator}"
                else:
                    new_conditions += f" {condition} {field} {operator} %s"
                    params.append(value)

            # Replace the WHERE clause with new conditions
            before_where = sql[:where_pos + 5]  # Include "WHERE"

            # Ensure there's a space between new_conditions and after_conditions
            if after_conditions and not after_conditions.startswith(' '):
                after_conditions = ' ' + after_conditions

            new_sql = before_where + " " + new_conditions.strip() + after_conditions
            return new_sql.strip()
        else:
            # No WHERE clause exists, need to add one
            # Find where to insert WHERE (before GROUP BY or ORDER BY)
            group_by_pos = sql_upper.find("GROUP BY")
            order_by_pos = sql_upper.find("ORDER BY")

            insert_pos = len(sql)
            if group_by_pos != -1:
                insert_pos = group_by_pos
            elif order_by_pos != -1:
                insert_pos = order_by_pos

            before_insert = sql[:insert_pos].strip()
            after_insert = sql[insert_pos:] if insert_pos < len(sql) else ""

            # Build WHERE clause with custom conditions
            where_conditions = []
            first_condition = True

            for clause in valid_clauses:
                field = clause.get('field', '').strip()
                operator = clause.get('operator', '=').strip().upper()
                value = clause.get('value', '').strip()

                if first_condition:
                    condition = "WHERE"
                    first_condition = False
                else:
                    condition = clause.get('condition', 'AND').strip().upper()

                if operator == 'LIKE':
                    where_conditions.append(f"{condition} {field} ILIKE %s")
                    params.append(f"%{value}%")
                elif operator == 'NOT LIKE':
                    where_conditions.append(f"{condition} {field} NOT ILIKE %s")
                    params.append(f"%{value}%")
                elif operator == 'IN':
                    values = [v.strip() for v in str(value).split(',')]
                    placeholders = ','.join(['%s'] * len(values))
                    where_conditions.append(f"{condition} {field} IN ({placeholders})")
                    params.extend(values)
                elif operator in ['IS NULL', 'IS NOT NULL']:
                    where_conditions.append(f"{condition} {field} {operator}")
                else:
                    where_conditions.append(f"{condition} {field} {operator} %s")
                    params.append(value)

            if where_conditions:
                where_clause = " ".join(where_conditions)

                # Ensure proper spacing
                new_sql = before_insert + " " + where_clause.strip()
                if after_insert:
                    if after_insert and not after_insert[0].isspace():
                        new_sql += " "
                    new_sql += after_insert
                return new_sql.strip()
            else:
                return sql

    def has_report_permission(self, user, report):
        """Check if user has permission to run report"""
        if user.is_superuser:
            return True

        if not report.allowed_groups.exists():
            return True

        user_groups = user.groups.all()
        return report.allowed_groups.filter(id__in=user_groups.values_list('id', flat=True)).exists()

    def _save_generated_report(self, content, extension, filename, username):
        """Save a copy of a generated report to the reports export directory."""
        import os
        report_dir = os.path.join(settings.BASE_DIR, settings.REPORT_EXPORT_DIR)
        os.makedirs(report_dir, exist_ok=True)
        fpath = os.path.join(report_dir, filename)
        mode = 'wb' if isinstance(content, bytes) else 'w'
        with open(fpath, mode) as f:
            f.write(content)
        # Write a companion metadata file with the username
        meta_path = os.path.join(report_dir, f'{filename}.meta')
        with open(meta_path, 'w') as f:
            f.write(f'user={username}')
        logger.info(f'Saved generated report: {fpath}')

    def _build_excel(self, df):
        """Build Excel file content as bytes."""
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Report', index=False)
        output.seek(0)
        return output.getvalue()

    def _build_csv(self, df):
        """Build CSV file content as string."""
        output = io.StringIO()
        df.to_csv(output, index=False)
        return output.getvalue()

    def _build_pdf(self, df, report_name, parameters):
        """Build PDF file content as bytes."""
        from silrec.components.proposals.doctopdf import render_report_pdf
        from silrec.components.proposals.models import SQLReport
        report = SQLReport.objects.filter(name=report_name).first()
        pdf_bytes = None
        if report:
            pdf_bytes = render_report_pdf(report, df, parameters)
        if pdf_bytes:
            return pdf_bytes
        buffer = io.BytesIO()
        p = canvas.Canvas(buffer, pagesize=letter)
        width, height = letter
        p.setFont("Helvetica-Bold", 16)
        p.drawString(50, height - 50, report_name)
        p.setFont("Helvetica", 10)
        y = height - 80
        for _, row in df.head(50).iterrows():
            text = ' | '.join(str(v) for v in row)
            p.drawString(50, y, text[:120])
            y -= 14
            if y < 40:
                p.showPage()
                y = height - 40
        p.save()
        buffer.seek(0)
        return buffer.getvalue()

    def _build_shapefile(self, df):
        """Build shapefile content as bytes (zip)."""
        import tempfile, shutil
        from shapely import wkb
        from geopandas import GeoDataFrame
        tmpdir = tempfile.mkdtemp()
        shp_path = os.path.join(tmpdir, 'export.shp')
        try:
            gdf = GeoDataFrame(df) if isinstance(df, pd.DataFrame) and not isinstance(df, GeoDataFrame) else df.copy()
            # Find the geometry column — it may contain hex WKB strings
            geom_col = None
            for col in ('geom', 'geometry', 'the_geom', 'wkb_geometry'):
                if col in gdf.columns:
                    geom_col = col
                    break
            if geom_col is not None:
                # Decode hex WKB strings to Shapely geometry objects
                gdf[geom_col] = gdf[geom_col].apply(
                    lambda v: wkb.loads(v, hex=True) if isinstance(v, str) and v else v
                )
                gdf = gdf.rename(columns={geom_col: 'geometry'})
                gdf = gdf.set_geometry('geometry')
                gdf = gdf.set_crs(settings.CRS_GDA94, allow_override=True)
            if gdf.geometry.isna().all():
                gdf = gdf.drop(columns=['geometry'])
            if 'geometry' in gdf.columns:
                gdf.to_file(shp_path, driver='ESRI Shapefile')
            else:
                gdf.to_csv(os.path.join(tmpdir, 'export.csv'), index=False)
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as zf:
                for f in os.listdir(tmpdir):
                    zf.write(os.path.join(tmpdir, f), f)
            zip_buf.seek(0)
            return zip_buf.getvalue()
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def export_excel(self, df, report_name):
        """Export DataFrame to Excel"""
        output = io.BytesIO()

        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Report', index=False)

        output.seek(0)

        response = HttpResponse(
            output,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename="{report_name}.xlsx"'
        return response

    def export_csv(self, df, report_name):
        """Export DataFrame to CSV"""
        output = io.StringIO()
        df.to_csv(output, index=False)

        response = HttpResponse(output.getvalue(), content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="{report_name}.csv"'
        return response

    def export_pdf(self, df, report_name, parameters):
        """Export DataFrame to PDF using docx template or fallback reportlab"""
        from silrec.components.proposals.doctopdf import render_report_pdf

        # Look up the report by name to find its template
        from silrec.components.proposals.models import SQLReport
        report = SQLReport.objects.filter(name=report_name).first()

        pdf_bytes = None
        if report:
            pdf_bytes = render_report_pdf(report, df, parameters)

        if pdf_bytes:
            response = HttpResponse(pdf_bytes, content_type='application/pdf')
            response['Content-Disposition'] = f'attachment; filename="{report_name}.pdf"'
            return response

        # Fallback to reportlab-based PDF
        buffer = io.BytesIO()
        p = canvas.Canvas(buffer, pagesize=letter)
        width, height = letter

        # Add title
        p.setFont("Helvetica-Bold", 16)
        p.drawString(50, height - 50, report_name)

        # Add parameters
        p.setFont("Helvetica", 10)
        y = height - 80

        if parameters:
            p.drawString(50, y, "Parameters:")
            y -= 20

            for key, value in parameters.items():
                if value:
                    p.drawString(70, y, f"{key}: {value}")
                    y -= 15

        # Add table
        y -= 30

        # Convert DataFrame to list of lists for table
        table_data = [df.columns.tolist()] + df.head(100).values.tolist()  # Limit to 100 rows for PDF

        # Create table
        table = Table(table_data)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))

        # Draw table
        table.wrapOn(p, width - 100, height)
        table.drawOn(p, 50, y - table._height)

        p.showPage()
        p.save()

        buffer.seek(0)

        response = HttpResponse(buffer, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{report_name}.pdf"'
        return response

    def export_shapefile(self, df, report_name):
        """Export DataFrame to a zipped shapefile (.shz).

        Requires a 'geom' or 'geometry' column with EWKB hex or WKT geometry strings.
        """
        import zipfile
        import tempfile
        import geopandas as gpd
        from shapely import wkb, wkt
        from shapely.errors import GEOSException

        # Validate geospatial data presence
        geom_col = None
        for col_lower in ('geom', 'geometry'):
            matches = [c for c in df.columns if c.lower() == col_lower]
            if matches:
                geom_col = matches[0]
                break

        if not geom_col:
            raise serializers.ValidationError(
                f"The report '{report_name}' does not contain a geometry column "
                f"(expected 'geom' or 'geometry') and cannot be exported as shapefile."
            )

        def _parse_geom(val):
            if val is None or (isinstance(val, str) and not val.strip()):
                return None
            val_str = str(val).strip()
            try:
                return wkb.loads(val_str, hex=True)
            except (GEOSException, ValueError, TypeError):
                pass
            try:
                return wkt.loads(val_str)
            except (GEOSException, ValueError, TypeError):
                pass
            raise ValueError(f"Cannot parse geometry value: {val_str[:80]}...")

        try:
            df_geom = df.copy()
            # Drop rows with null geometry before processing
            orig_len = len(df_geom)
            df_geom = df_geom.dropna(subset=[geom_col])
            if df_geom.empty:
                raise serializers.ValidationError(
                    f"No rows with non-null geometry found in column '{geom_col}'."
                )
            df_geom['geometry'] = df_geom[geom_col].apply(_parse_geom)
            # Drop any rows where geometry parsing returned None
            df_geom = df_geom.dropna(subset=['geometry'])
            if df_geom.empty:
                raise serializers.ValidationError(
                    "No valid geometries could be parsed from the data."
                )
            gdf = gpd.GeoDataFrame(df_geom, geometry='geometry', crs=settings.CRS_GDA94)
            gdf = gdf.drop(columns=[geom_col], errors='ignore')

            buffer = io.BytesIO()
            safe_name = report_name.replace(' ', '_')
            with tempfile.TemporaryDirectory() as tmpdir:
                shp_stem = os.path.join(tmpdir, safe_name[:50])
                gdf.to_file(shp_stem, driver='ESRI Shapefile')

                with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
                    if os.path.isdir(shp_stem):
                        for fname in os.listdir(shp_stem):
                            fpath = os.path.join(shp_stem, fname)
                            zf.write(fpath, fname)
                    else:
                        for ext in ('.shp', '.shx', '.dbf', '.prj'):
                            fpath = shp_stem + ext
                            if os.path.isfile(fpath):
                                zf.write(fpath, os.path.basename(fpath))

            buffer.seek(0)
            response = HttpResponse(buffer, content_type='application/zip')
            response['Content-Disposition'] = f'attachment; filename="{safe_name}.shz"'
            return response

        except Exception as e:
            logger.error(f"Shapefile export failed for {report_name}: {e}", exc_info=True)
            raise serializers.ValidationError(
                f"Shapefile export failed: {str(e)}. Ensure the geometry column "
                f"contains valid EWKB hex or WKT geometry strings."
            )

    @action(detail=True, methods=['get'])
    def preview(self, request, pk=None):
        """Preview report with sample data (first 10 rows)"""
        report = self.get_object()

        # Check permissions
        if not self.has_report_permission(request.user, report):
            raise PermissionDenied("You don't have permission to preview this report")

        # Get parameters from query params
        parameters = {}
        custom_clauses = []

        # Group parameters by name (handle multiple values for same parameter)
        for key, value in request.query_params.items():
            if key.startswith('param_'):
                param_name = key[6:]  # Remove 'param_' prefix

                # Clean up the value (remove extra plus signs)
                clean_value = value.replace('+', ' ').strip()
                if clean_value:
                    if param_name not in parameters:
                        parameters[param_name] = []
                    parameters[param_name].append(clean_value)
            elif key == 'custom_clauses':
                try:
                    custom_clauses = json.loads(value)
                except json.JSONDecodeError:
                    custom_clauses = []

        # Check field_type from report configuration
        # For multiselect fields, keep as list even if only one value
        field_types = {}
        for clause in report.where_clauses:
            if 'parameter_name' in clause:
                field_types[clause['parameter_name']] = clause.get('field_type', 'select')

        logger.info(f"Field types from report: {field_types}")
        logger.info(f"Raw parameters before conversion: {parameters}")

        # Convert parameters based on field_type
        for key in list(parameters.keys()):
            if key in field_types and field_types[key] == 'multiselect':
                # For multiselect, always keep as list
                # Filter out empty values
                filtered_values = [v for v in parameters[key] if v and str(v).strip()]
                if filtered_values:
                    parameters[key] = filtered_values
                else:
                    del parameters[key]
            elif len(parameters[key]) == 1:
                # For other field types, use single value
                parameters[key] = parameters[key][0]
            else:
                # Multiple values for non-multiselect field - keep as array
                # Filter out empty values
                filtered_values = [v for v in parameters[key] if v and str(v).strip()]
                if filtered_values:
                    parameters[key] = filtered_values
                else:
                    del parameters[key]

        logger.info(f"Processed parameters for preview: {parameters}")

        try:
            sql, params = report.get_full_sql(parameters)

            # Add custom clauses if provided
            if custom_clauses:
                sql = self._add_custom_clauses(sql, custom_clauses, params)

            # Add LIMIT for preview
            if "LIMIT" not in sql.upper():
                sql += " LIMIT 10"

            logger.info(f"Preview SQL: {sql}")
            logger.info(f"Preview params: {params}")

            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()

            data = []
            for row in rows:
                data.append(dict(zip(columns, row)))

            return Response({
                'report_name': report.name,
                'sql': sql,
                'parameters': parameters,
                'custom_clauses': custom_clauses,
                'data': data,
                'columns': columns,
                'row_count': len(rows)
            })

        except Exception as e:
            logger.error(f'Error previewing report: {e}')
            import traceback
            traceback.print_exc()
            return Response(
                {'error': f'Error previewing report: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=['get'])
    def available_fields(self, request, pk=None):
        """Get available fields from the SQL query for dropdown"""
        report = self.get_object()

        try:
            # Get fields from the SELECT clause
            select_fields = report.get_available_fields()

            # Combine and format for dropdown
            fields = []

            # Add SELECT fields first
            for field in select_fields:
                fields.append({
                    'value': field,
                    'label': field,
                    'type': 'select_field'
                })

            return Response(fields)

        except Exception as e:
            logger.error(f"Error getting available fields: {e}")
            import traceback
            traceback.print_exc()
            return Response(
                {'error': f'Error getting available fields: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )




class SearchThrottle(UserRateThrottle):
    rate = '500/hour'

class SearchByTextView(APIView):
    """API endpoint for searching text across multiple models"""

    throttle_classes = [SearchThrottle]

    def post(self, request):
        """Handle POST request for text search"""
        # Merge POST data with query params for flexibility
        data = request.data.copy()
        logger.info(f'POST: Request Data: {request.data}')

        # Also check query params for datatable parameters
        for key in ['draw', 'start', 'length', 'order[0][column]', 'order[0][dir]', 'search[value]']:
            if key in request.query_params:
                data[key] = request.query_params.get(key)

        # Use export serializer for POST requests to allow larger page sizes
        serializer = TextSearchExportSerializer(data=data)

        if not serializer.is_valid():
            logger.warning(f"Text search validation errors: {serializer.errors}")
            return Response(
                {'error': 'Invalid request', 'details': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )

        data = serializer.validated_data

        # Allow larger page size for export (POST) requests
        length = data.get('length')
        if length and length > 1000:
            data['length'] = min(length, 50000)

        try:
            results, total_records, filtered_records = self.perform_search(data)

            # Serialize the results
            serialized_results = []
            for result in results:
                # Build details string based on available fields
                details = []
                if result.get('obj_code'):
                    details.append(f"Objective: {result['obj_code']}")
                if result.get('task_name'):
                    details.append(f"Task: {result['task_name']}")
                if result.get('polygon_name'):
                    details.append(f"Polygon: {result['polygon_name']}")
                if result.get('compartment'):
                    details.append(f"Compartment: {result['compartment']}")

                # Add the details field to the result
                result['details'] = '<br/>'.join(details) if details else 'No additional details'
                serialized_results.append(result)

            # Prepare response for datatable
            response_data = {
                'draw': data.get('draw', 1),
                'recordsTotal': total_records,
                'recordsFiltered': filtered_records,
                'data': serialized_results
            }

            return Response(response_data)

        except Exception as e:
            logger.error(f"Error performing text search: {str(e)}", exc_info=True)
            return Response(
                {'error': 'Search failed', 'message': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def get(self, request):
        """Handle GET request for text search"""
        # Convert GET params to match POST format
        data = request.GET.dict()

        # Handle fields parameter - it might come as fields[]=value1&fields[]=value2
        # or as fields=value1,value2,value3
        fields = []

        # Check for array format: fields[]=value1&fields[]=value2
        if 'fields[]' in data:
            # Handle array format
            fields_param = request.GET.getlist('fields[]')
            fields = [field.strip() for field in fields_param if field.strip()]
        elif 'fields' in data and data['fields']:
            # Handle comma-separated format
            fields = [field.strip() for field in data['fields'].split(',') if field.strip()]

        # If no fields specified, use default
        if not fields:
            fields = ['comments', 'description', 'title', 'name', 'results']

        data['fields'] = fields

        # Parse JSON strings for order and search parameters
        if 'order' in data and data['order']:
            try:
                data['order'] = json.loads(data['order'])
            except (json.JSONDecodeError, TypeError):
                data['order'] = []

        if 'search' in data and data['search']:
            try:
                data['search'] = json.loads(data['search'])
            except (json.JSONDecodeError, TypeError):
                data['search'] = {}

        # Handle datatable parameters
        if 'draw' in data:
            try:
                data['draw'] = int(data['draw'])
            except (ValueError, TypeError):
                data['draw'] = 1

        if 'start' in data:
            try:
                data['start'] = int(data['start'])
            except (ValueError, TypeError):
                data['start'] = 0

        if 'length' in data:
            try:
                data['length'] = int(data['length'])
            except (ValueError, TypeError):
                data['length'] = 25

        serializer = TextSearchRequestSerializer(data=data)

        if not serializer.is_valid():
            logger.warning(f"GET text search validation errors: {serializer.errors}")
            return Response(
                {'error': 'Invalid request', 'details': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST
            )

        data = serializer.validated_data

        try:
            results, total_records, filtered_records = self.perform_search(data)

            # Serialize the results
            serialized_results = []
            for result in results:
                # Build details string
                details = []
                if result.get('obj_code'):
                    details.append(f"Objective: {result['obj_code']}")
                if result.get('task_name'):
                    details.append(f"Task: {result['task_name']}")
                if result.get('polygon_name'):
                    details.append(f"Polygon: {result['polygon_name']}")
                if result.get('compartment'):
                    details.append(f"Compartment: {result['compartment']}")

                result['details'] = '<br/>'.join(details) if details else 'No additional details'
                serialized_results.append(result)

            response_data = {
                'draw': int(data.get('draw', 1)),
                'recordsTotal': total_records,
                'recordsFiltered': filtered_records,
                'data': serialized_results
            }

            return Response(response_data)

        except Exception as e:
            logger.error(f"Error performing text search: {str(e)}", exc_info=True)
            return Response(
                {'error': 'Search failed', 'message': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def get_model_config_from_db(self):
        """Get model configuration from database"""
        from silrec.components.proposals.models import (
            TextSearchModelConfig,
            TextSearchFieldDisplay
        )

        config = {}
        try:
            # Get all active model configurations
            model_configs = TextSearchModelConfig.objects.filter(
                is_active=True
            ).order_by('order')

            for db_config in model_configs:
                config[db_config.key] = {
                    'model': db_config.model_name,
                    'display_name': db_config.display_name,
                    'search_fields': db_config.get_search_fields_list(),
                    'date_field': db_config.date_field,
                    'id_field': db_config.id_field,
                    'detail_fields': db_config.detail_fields or [],
                    'url_pattern': db_config.url_pattern,
                }

            if not config:
                config = self.get_default_model_config()
        except Exception as e:
            logger.warning(f"Error loading model config from DB: {e}")
            # Fallback to default configuration if DB is not ready
            config = self.get_default_model_config()

        return config

    def get_field_display_from_db(self):
        """Get field display names from database"""
        from silrec.components.proposals.models import TextSearchFieldDisplay

        field_display = {}
        try:
            # Get all active field displays
            field_displays = TextSearchFieldDisplay.objects.filter(
                is_active=True
            ).order_by('order')

            for field_display_obj in field_displays:
                field_display[field_display_obj.field_name] = field_display_obj.display_name
        except Exception as e:
            logger.warning(f"Error loading field display from DB: {e}")
            # Fallback to default if DB is not ready
            field_display = self.get_default_field_display()

        return field_display

    def get_default_model_config(self):
        """Default fallback configuration"""
        return {
            'proposal': {
                'model': 'silrec.Proposal',
                'display_name': 'Proposals',
                'search_fields': ['processing_status', 'title'],
                'date_field': 'created_date',
                'id_field': 'id',
                'detail_fields': ['title'],
                'url_pattern': '/internal/proposal/{id}/'
            },
            'polygon': {
                'model': 'forest_blocks.Polygon',
                'display_name': 'Polygons',
                'search_fields': ['name'],
                'date_field': 'created_on',
                'id_field': 'polygon_id',
                'detail_fields': ['compartment', 'polygon_name'],
                'url_pattern': '/internal/polygon/{id}/'
            },
            'treatment_xtra': {
                'model': 'forest_blocks.Treatmentxtra',
                'display_name': 'Treatment Extras',
                'search_fields': ['zresult_standard'],
                'date_field': 'treatment__created_on',
                'id_field': 'treatment_xtra_id',
                'detail_fields': [],
                'url_pattern': '/internal/treatment-extra/{id}/'
            },
            'cohort': {
                'model': 'forest_blocks.Cohort',
                'display_name': 'Cohorts',
                'search_fields': ['comments', 'obj_code', 'species'],
                'date_field': 'created_on',
                'id_field': 'cohort_id',
                'detail_fields': [],
                'url_pattern': '/internal/cohorts/{id}/'
            },
            'treatment': {
                'model': 'forest_blocks.Treatment',
                'display_name': 'Treatments',
                'search_fields': ['results', 'reference'],
                'date_field': 'created_on',
                'id_field': 'treatment_id',
                'detail_fields': ['task_name'],
                'url_pattern': '/internal/treatment/{id}/'
            },
            'treatment_xtra': {
                'model': 'forest_blocks.Treatmentxtra',
                'display_name': 'Treatment Extras',
                'search_fields': ['zresult_standard'],
                'date_field': 'treatment__created_on',
                'id_field': 'treatment_xtra_id',
                'detail_fields': [],
                'url_pattern': '/internal/treatment/{treatment_id}/treatment-extra/{id}/'
            },
            'survey_assessment_document': {
                'model': 'forest_blocks.SurveyAssessmentDocument',
                'display_name': 'Survey Documents',
                'search_fields': ['description', 'title'],
                'date_field': 'created_on',
                'id_field': 'document_id',
                'detail_fields': [],
                'url_pattern': '/internal/survey-document/{id}/'
            },
            'silviculturist_comment': {
                'model': 'forest_blocks.SilviculturistComment',
                'display_name': 'Silviculturist Comments',
                'search_fields': ['comment'],
                'date_field': 'created_on',
                'id_field': 's_comment_id',
                'detail_fields': [],
                'url_pattern': '/internal/silviculturist-comment/{id}/'
            },
            'prescription': {
                'model': 'forest_blocks.Prescription',
                'display_name': 'Prescriptions',
                'search_fields': ['comment'],
                'date_field': 'task__created_on',
                'id_field': 'prescription_id',
                'detail_fields': [],
                'url_pattern': '/internal/prescription/{id}/'
            },
            'polygon': {
                'model': 'forest_blocks.Polygon',
                'display_name': 'Polygons',
                'search_fields': ['name'],
                'date_field': 'created_on',
                'id_field': 'polygon_id',
                'detail_fields': ['compartment', 'polygon_name'],
                'url_pattern': '/internal/'
            }
        }

    def get_default_field_display(self):
        """Default fallback field display names"""
        return {
            'comment': 'Comments',
            'comments': 'Comments',
            'description': 'Description',
            'title': 'Title',
            'name': 'Name',
            'results': 'Results',
            'reference': 'Reference',
            'extra_info': 'Extra Info',
            'herbicide_app_spec': 'Herbicide Spec',
            'obj_code': 'Obj Code',
            'species': 'Species',
            'task_description': 'Task Description',
            'processing_status': 'Processing Status',
            'zresult_standard': 'Z Result Standard',
        }

    def perform_search(self, params):
        """Perform the actual text search across models"""
        search_text = params['search_text']
        match_type = params['match_type']
        date_from = params.get('date_from')
        date_to = params.get('date_to')
        case_sensitive = params.get('case_sensitive', False)
        model_filter = params.get('model', 'all')
        fields_filter = params.get('fields', [])
        filter_post_2024_only = params.get('filter_post_2024_only', False)

        # Pagination parameters
        start = params.get('start', 0)
        length = params.get('length', 25)

        all_results = []
        total_records = 0
        filtered_records = 0

        # Get configurations from database (with fallback)
        MODEL_CONFIG = self.get_model_config_from_db()
        FIELD_DISPLAY_NAMES = self.get_field_display_from_db()

        #import ipdb; ipdb.set_trace()
        # Determine which models to search
        models_to_search = MODEL_CONFIG.keys() if model_filter == 'all' else [model_filter]

        logger.info(f'Search Text: {search_text}')
        logger.info(f'Fields Filter: {fields_filter}')
        logger.info(f'Model Filter: {model_filter}')
        logger.info(f'Models To Search: {models_to_search}')

        for model_key in models_to_search:
            if model_key not in MODEL_CONFIG:
                continue

            config = MODEL_CONFIG[model_key]

            try:
                # Get the actual model class
                app_label, model_name = config['model'].split('.')
                model_class = apps.get_model(app_label, model_name)

                if model_class is None:
                    logger.warning(f"Text search: model '{config['model']}' not found (app_label={app_label}, model_name={model_name})")
                    continue

                # Build the queryset
                queryset = model_class.objects.all()

                # Apply date filters if provided
                date_field = config.get('date_field', 'created_on')

                # Handle foreign key date fields (like 'task__created_on')
                if '__' in date_field:
                    # For filtering, we can use the double underscore directly
                    if date_from:
                        queryset = queryset.filter(**{f"{date_field}__gte": date_from})
                    if date_to:
                        date_to_plus_one = date_to + timedelta(days=1)
                        queryset = queryset.filter(**{f"{date_field}__lt": date_to_plus_one})
                else:
                    # For simple date fields
                    if date_from:
                        queryset = queryset.filter(**{f"{date_field}__gte": date_from})
                    if date_to:
                        date_to_plus_one = date_to + timedelta(days=1)
                        queryset = queryset.filter(**{f"{date_field}__lt": date_to_plus_one})

                # Get total records count for this model
                total_count = queryset.count()
                total_records += total_count

                # Apply post-2024 filter — restrict to records linked to
                # Operations with plan_period in OP_PLAN_PERIOD.
                if filter_post_2024_only:
                    plan_periods = settings.OP_PLAN_PERIOD
                    op_ids = list(Operation.objects.filter(
                        plan_period__in=plan_periods
                    ).values_list('op_id', flat=True))
                    if model_key == 'cohort':
                        queryset = queryset.filter(op_id__in=op_ids)
                    elif model_key == 'treatment':
                        queryset = queryset.filter(cohort__op_id__in=op_ids)
                    elif model_key == 'treatment_xtra':
                        queryset = queryset.filter(treatment__cohort__op_id__in=op_ids)

                # Build search conditions
                search_conditions = Q()

                # Determine which fields to search in this model.
                # When searching a specific model, restrict to user-selected fields.
                # When searching 'all', use the model's full search_fields config
                # to ensure all relevant data is found.
                model_search_fields = []
                if model_filter != 'all' and fields_filter:
                    model_search_fields = [f for f in fields_filter if f in config['search_fields']]
                else:
                    model_search_fields = config['search_fields']

                logger.info(f'{model_name}: total_count={total_count}, search_fields={model_search_fields}')

                if not model_search_fields:
                    continue

                # Create search conditions for each field
                for field in model_search_fields:
                    if hasattr(model_class, field):
                        field_lookup = f"{field}__"

                        # Apply the appropriate lookup based on match type and case sensitivity
                        if match_type == 'exact':
                            if case_sensitive:
                                field_lookup += 'exact'
                            else:
                                field_lookup += 'iexact'
                        elif match_type == 'starts_with':
                            if case_sensitive:
                                field_lookup += 'startswith'
                            else:
                                field_lookup += 'istartswith'
                        elif match_type == 'ends_with':
                            if case_sensitive:
                                field_lookup += 'endswith'
                            else:
                                field_lookup += 'iendswith'
                        else:  # contains (default)
                            if case_sensitive:
                                field_lookup += 'contains'
                            else:
                                field_lookup += 'icontains'

                        search_conditions |= Q(**{field_lookup: search_text})

                # Apply the search conditions
                queryset = queryset.filter(search_conditions)

                # Get filtered count for this model
                filtered_count = queryset.count()
                filtered_records += filtered_count
                logger.info(f'{model_name}({filtered_count}) - Search Conditions: {search_conditions}')

                # When searching a single model, paginate at the DB level
                # using the DataTables start/length directly.
                # For 'all' models, fetch all results (no cap) since the
                # in-memory pagination at the end handles slicing.
                if model_filter != 'all' and length:
                    db_limit = length
                    db_offset = start
                    queryset = queryset[db_offset:db_offset + db_limit]
                else:
                    # 'all' mode: collect everything across models
                    pass

                for obj in queryset:
                    # Find which field(s) contain the search text
                    matching_fields = []

                    for field in model_search_fields:
                        if hasattr(obj, field):
                            field_value = getattr(obj, field)
                            if field_value:
                                field_str = str(field_value)
                                search_text_lower = search_text.lower()
                                field_value_lower = field_str.lower()

                                if match_type == 'exact':
                                    matches = (field_str == search_text) if case_sensitive else (
                                        field_value_lower == search_text_lower)
                                elif match_type == 'starts_with':
                                    if case_sensitive:
                                        matches = field_str.startswith(search_text)
                                    else:
                                        matches = field_value_lower.startswith(search_text_lower)
                                elif match_type == 'ends_with':
                                    if case_sensitive:
                                        matches = field_str.endswith(search_text)
                                    else:
                                        matches = field_value_lower.endswith(search_text_lower)
                                else:  # contains
                                    if case_sensitive:
                                        matches = search_text in field_str
                                    else:
                                        matches = search_text_lower in field_value_lower

                                if matches:
                                    matching_fields.append(field)

                    # Create a result for each matching field
                    for field in matching_fields:
                        field_value = getattr(obj, field)

                        # Get preview text
                        preview = str(field_value)
                        if len(preview) > 200:
                            preview = preview[:200] + '...'

                        # Get date field value - handle foreign key traversal
                        date_field = config.get('date_field', 'created_on')
                        created_date = None

                        try:
                            if '__' in date_field:
                                # Traverse foreign key relationship
                                parts = date_field.split('__')
                                current_obj = obj
                                for part in parts:
                                    if hasattr(current_obj, part):
                                        current_obj = getattr(current_obj, part)
                                    else:
                                        current_obj = None
                                        break
                                if current_obj:
                                    created_date = current_obj
                            else:
                                # Simple field
                                if hasattr(obj, date_field):
                                    created_date = getattr(obj, date_field, None)
                        except Exception as e:
                            logger.warning(f"Error getting date for {model_key}: {e}")
                            created_date = None

                        # Get ID field value
                        id_field = config.get('id_field', 'id')
                        record_id = getattr(obj, id_field, None)

                        if record_id is None:
                            continue

                        # Build result object
                        result = {
                            'model_type': model_key,
                            'model_display': config['display_name'],
                            'record_id': record_id,
                            'field_found': field,
                            'field_display': FIELD_DISPLAY_NAMES.get(field, field),
                            'text_preview': preview,
                            'matching_text': str(field_value),
                            'created_on': created_date,
                            'created_by': self._get_created_by(obj),
                            'action_url': config['url_pattern'].format(id=record_id)
                        }

                        # Add detail fields if they exist
                        for detail_field in config.get('detail_fields', []):
                            if hasattr(obj, detail_field):
                                detail_value = getattr(obj, detail_field, None)
                                if detail_value:
                                    result[detail_field] = str(detail_value)

                        all_results.append(result)

            except Exception as e:
                logger.warning(f"Error searching model {model_key}: {str(e)}", exc_info=True)
                continue

        # Fix for sorting: Convert all dates to proper datetime objects or None
        for result in all_results:
            created_on = result.get('created_on')
            if created_on:
                # Check if it's a date/datetime object
                if isinstance(created_on, (date, datetime)):
                    # It's already a date/datetime, keep it
                    pass
                elif hasattr(created_on, 'date') and callable(getattr(created_on, 'date', None)):
                    # It might be a model instance with a date() method
                    try:
                        result['created_on'] = created_on.date()
                    except:
                        result['created_on'] = None
                else:
                    # Not a date, set to None
                    result['created_on'] = None

        # Apply ordering (by created date desc by default)
        # Handle None dates by putting them at the end
        all_results.sort(key=lambda x: (
            x['created_on'] if x['created_on'] and isinstance(x['created_on'], (date, datetime))
            else datetime.min
        ), reverse=True)

        # Use the full DB-level filtered count for single-model searches
        # (since pagination happened at the DB level).
        # For multi-model ('all') searches, use the in-memory result count.
        if model_filter == 'all':
            total_records = len(all_results)
            filtered_records = len(all_results)
        else:
            total_records = filtered_records
            filtered_records = filtered_records

        # Apply pagination (only for multi-model searches where results
        # were not already paginated at the DB level).
        if model_filter != 'all':
            paginated_results = all_results
        elif start < len(all_results):
            end = min(start + length, len(all_results))
            paginated_results = all_results[start:end]
        else:
            paginated_results = []

        return paginated_results, total_records, filtered_records

    # Keep the rest of the methods (_get_created_by, post, get) unchanged


    def _get_created_by(self, obj):
        """Extract created by information from object"""
        # Try common field names
        for field in ['created_by', 'creator', 'author', 'user', 'created_by_user']:
            if hasattr(obj, field):
                creator = getattr(obj, field)
                if creator:
                    if hasattr(creator, 'username'):
                        return creator.username
                    elif hasattr(creator, 'get_full_name'):
                        full_name = creator.get_full_name()
                        if full_name.strip():
                            return full_name
                        else:
                            return creator.username if hasattr(creator, 'username') else str(creator)
                    else:
                        return str(creator)

        # Check for foreign key to User
        for field in obj._meta.get_fields():
            if field.is_relation and field.related_model:
                related_model_name = field.related_model._meta.model_name.lower()
                if 'user' in related_model_name:
                    try:
                        user = getattr(obj, field.name)
                        if user:
                            if hasattr(user, 'username'):
                                return user.username
                    except:
                        pass

        # Try to get from common methods
        if hasattr(obj, 'get_created_by'):
            try:
                creator = obj.get_created_by()
                if creator:
                    return str(creator)
            except:
                pass

        return 'Unknown'


class TextSearchFieldDisplayViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for TextSearchFieldDisplay model"""
    queryset = TextSearchFieldDisplay.objects.filter(is_active=True)
    serializer_class = TextSearchFieldDisplaySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Filter by model key if provided"""
        queryset = super().get_queryset()

        model_key = self.request.query_params.get('model', None)
        if model_key and model_key != 'all':
            # Get the model config for this key
            try:
                model_config = TextSearchModelConfig.objects.get(
                    key=model_key,
                    is_active=True
                )
                # Get search fields for this model
                search_fields = model_config.get_search_fields_list()
                if search_fields:
                    # Filter field displays to only include fields in this model
                    queryset = queryset.filter(field_name__in=search_fields)
            except TextSearchModelConfig.DoesNotExist:
                pass

        return queryset.order_by('order')


class TextSearchModelConfigViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for TextSearchModelConfig model"""
    queryset = TextSearchModelConfig.objects.filter(is_active=True)
    serializer_class = TextSearchModelConfigSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Order by order field"""
        return super().get_queryset().order_by('order')


class FormValidationRuleView(APIView):
    """API endpoint to get validation rules for a specific model"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        model_name = request.query_params.get('model', '').strip()
        if not model_name:
            return Response(
                {'error': 'model query parameter is required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        rules = FormValidationRule.objects.filter(
            model_name=model_name,
            is_active=True
        ).order_by('order', 'field_name')

        serializer = FormValidationRuleSerializer(rules, many=True)
        return Response(serializer.data)


class TextSearchFieldsByModelView(APIView):
    """API endpoint to get search fields for a specific model"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Get search fields for a specific model"""
        model_key = request.query_params.get('model', 'all')
        logger.info(f'GET: Request Data: {request.GET}')

        if model_key == 'all':
            # Get all active field displays across all models
            field_displays = TextSearchFieldDisplay.objects.filter(
                is_active=True
            ).order_by('order')

            # Also get all model configs to show which fields belong to which models
            model_configs = TextSearchModelConfig.objects.filter(
                is_active=True
            ).order_by('order')

            return Response({
                'fields': TextSearchFieldDisplaySerializer(field_displays, many=True).data,
                'models': TextSearchModelConfigSerializer(model_configs, many=True).data,
                'model_key': 'all'
            })

        # Get specific model config
        try:
            model_config = TextSearchModelConfig.objects.get(
                key=model_key,
                is_active=True
            )

            # Get search fields for this model
            search_fields = model_config.get_search_fields_list()

            # Get field displays for these search fields
            field_displays = TextSearchFieldDisplay.objects.filter(
                field_name__in=search_fields,
                is_active=True
            ).order_by('order')

            return Response({
                'fields': TextSearchFieldDisplaySerializer(field_displays, many=True).data,
                'model': TextSearchModelConfigSerializer(model_config).data,
                'model_key': model_key
            })

        except TextSearchModelConfig.DoesNotExist:
            return Response({
                'fields': [],
                'model': None,
                'model_key': model_key,
                'error': f'Model config for {model_key} not found'
            }, status=status.HTTP_404_NOT_FOUND)


class TextSearchAvailableModelsView(APIView):
    """API endpoint to get all available models for search"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Get all available models for search"""
        model_configs = TextSearchModelConfig.objects.filter(
            is_active=True
        ).order_by('order')

        data = [
            {
                'key': config.key,
                'display_name': config.display_name,
                'search_fields_count': len(config.get_search_fields_list()),
                'order': config.order
            }
            for config in model_configs
        ]

        # Add 'all' option
        data.insert(0, {
            'key': 'all',
            'display_name': 'All Records',
            'search_fields_count': TextSearchFieldDisplay.objects.filter(is_active=True).count(),
            'order': 0
        })

        return Response(data)


# Add imports at the top of api.py
import zipfile
import tempfile
import os
import geopandas as gpd
from django.contrib.gis.geos import GEOSGeometry
import json
from shapely.geometry import shape as shapely_shape
import fiona
from fiona.io import ZipMemoryFile
import traceback
from django.core.files.base import ContentFile


class ShapefileUploadView(APIView):
    """API endpoint for uploading and processing shapefiles - accepts zip OR individual components"""

    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        """Handle shapefile upload and processing - accepts zip file OR individual components"""
        try:
            # Validate request data
            serializer = ShapefileUploadSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {'error': 'Invalid request', 'details': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST
                )

            proposal_id = request.data.get('proposal_id')
            confirm_replace = request.data.get('confirm_replace', 'false').lower() == 'true'

            # Get proposal instance
            try:
                proposal = Proposal.objects.get(id=proposal_id)
            except Proposal.DoesNotExist:
                return Response(
                    {'error': f'Proposal with ID {proposal_id} not found'},
                    status=status.HTTP_404_NOT_FOUND
                )

             # TODO - any user can process other user's proposals - if they have correct Group permissions
#            # Check permissions
#            if not request.user.is_superuser and proposal.submitter != request.user.id:
#                return Response(
#                    {'error': 'You do not have permission to modify this proposal'},
#                    status=status.HTTP_403_FORBIDDEN
#                )

            # Check if there's an existing shapefile and confirmation is required
            existing_shapefile = proposal.shapefile_documents.last()
            if existing_shapefile and not confirm_replace:
                return Response({
                    'requires_confirmation': True,
                    'message': 'This will replace the existing shapefile and all processed data. Continue?',
                    'existing_filename': existing_shapefile.input_name
                }, status=status.HTTP_200_OK)

            # Determine if we're dealing with a zip file, geopackage, or individual components
            if 'shapefile' in request.FILES:
                shapefile = request.FILES['shapefile']
                name_lower = shapefile.name.lower()
                if name_lower.endswith('.zip') or name_lower.endswith('.shz'):
                    result = self.process_shapefile_from_zip(shapefile)
                elif name_lower.endswith('.gpkg'):
                    result = self.process_geopackage(shapefile)
                else:
                    return Response(
                        {'error': 'File must be a .zip, .shz, or .gpkg file'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
            else:
                # Individual components upload
                result = self.process_shapefile_components(request.FILES)

            if not result['success']:
                return Response(
                    {'error': result['message'], 'details': result.get('errors', [])},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Check polygon count limit
            from django.conf import settings
            max_polygons = settings.MAX_SHAPEFILE_POLYGONS
            if result['feature_count'] > max_polygons:
                return Response(
                    {
                        'error': 'max_polygons_exceeded',
                        'feature_count': result['feature_count'],
                        'max_polygons': max_polygons,
                        'details': [
                            f'The uploaded shapefile contains {result["feature_count"]} polygons, '
                            f'which exceeds the maximum of {max_polygons}. '
                            f'Please reduce the number of polygons and try again.'
                        ],
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Validate mandatory shapefile attributes (case-insensitive) and data types
            import geopandas as gpd
            import numpy as np
            gdf_type_check = gpd.GeoDataFrame.from_features(result['geojson']['features'])
            present_fields_lower = {c.lower(): c for c in gdf_type_check.columns}
            config_records = ShapefileAttributeConfig.objects.filter(
                application_type=proposal.application_type
            ).values('field_name', 'is_mandatory', 'data_type')
            missing_mandatory = []
            type_errors = []
            for rec in config_records:
                field_lower = rec['field_name'].lower()
                if rec['is_mandatory'] and field_lower not in present_fields_lower:
                    missing_mandatory.append(rec['field_name'])
                # data type check (skip when None/blank)
                if rec['data_type'] and field_lower in present_fields_lower:
                    actual_col = present_fields_lower[field_lower]
                    actual_val = gdf_type_check[actual_col]
                    non_null = actual_val.dropna()
                    if len(non_null) == 0:
                        continue
                    expected = rec['data_type']
                    mismatches = 0
                    try:
                        if expected == 'integer':
                            for v in non_null:
                                try:
                                    float(v)
                                except (ValueError, TypeError):
                                    mismatches += 1
                                    break
                                if float(v) != int(float(v)):
                                    mismatches += 1
                                    break
                        elif expected == 'float':
                            for v in non_null:
                                try:
                                    float(v)
                                except (ValueError, TypeError):
                                    mismatches += 1
                                    break
                        elif expected == 'boolean':
                            ok_vals = {'true', 'false', '1', '0', 'yes', 'no', 't', 'f'}
                            for v in non_null:
                                if str(v).strip().lower() not in ok_vals:
                                    mismatches += 1
                                    break
                        elif expected == 'date':
                            import pandas as pd
                            for v in non_null:
                                try:
                                    pd.to_datetime(v)
                                except (ValueError, TypeError):
                                    mismatches += 1
                                    break
                        # 'string' — always passes
                    except (ValueError, TypeError):
                        mismatches += 1
                    if mismatches:
                        type_errors.append(
                            f"'{rec['field_name']}' expects {expected} but the shapefile column contains incompatible values"
                        )
            if missing_mandatory:
                return Response(
                    {
                        'error': 'Shapefile is missing mandatory attributes',
                        'missing_mandatory': sorted(missing_mandatory),
                        'details': [
                            f'The shapefile is missing the following mandatory attribute(s): '
                            f'{", ".join(sorted(missing_mandatory))}. '
                            f'Please ensure your shapefile includes these columns.'
                        ],
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )
            if type_errors:
                return Response(
                    {
                        'error': 'Shapefile attribute data type mismatch',
                        'type_errors': type_errors,
                        'details': type_errors,
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Wrap all DB writes in a transaction so any failure triggers a rollback
            saved_docs = []
            with transaction.atomic():
                # Delete existing shapefile if it exists
                if existing_shapefile:
                    self.delete_existing_shapefile(proposal)

                # Save the new shapefile components
                self.save_shapefile_components(proposal, request.FILES, result)

                # Save GeoJSON to proposal
                proposal.shapefile_json = result['geojson']
                proposal.geojson_data_processed = None  # Clear processed data
                proposal.geojson_data_processed_iters = None
                proposal.processing_status=Proposal.PROCESSING_STATUS_DRAFT
                proposal.save()

            # Serialize and return the updated proposal
            serializer = ProposalSerializer(proposal, context={'request': request})

            return Response({
                'success': True,
                'message': f'Shapefile processed successfully. {result["feature_count"]} features loaded.',
                'proposal': serializer.data,
                'feature_count': result['feature_count'],
                'warnings': result.get('warnings', [])
            })

        except Exception as e:
            logger.error(f"Error processing shapefile: {str(e)}", exc_info=True)
            # Clean up any uploaded shapefile files from disk if they were saved
            try:
                stale = ShapefileDocument.objects.filter(proposal_id=proposal_id)
                for doc in stale:
                    if doc._file:
                        doc._file.delete(save=False)
                    doc.delete()
            except Exception:
                pass
            return Response(
                {'error': f'Error processing shapefile: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def process_shapefile_components(self, files):
        """
        Process shapefile from individual component files
        """
        try:
            import tempfile
            import os
            import geopandas as gpd
            import json
            import shutil

            # Extract component files
            shp_file = None
            shx_file = None
            dbf_file = None
            prj_file = None

            for key, file_obj in files.items():
                if key.endswith('.shp') or key == 'shp':
                    shp_file = file_obj
                elif key.endswith('.shx') or key == 'shx':
                    shx_file = file_obj
                elif key.endswith('.dbf') or key == 'dbf':
                    dbf_file = file_obj
                elif key.endswith('.prj') or key == 'prj':
                    prj_file = file_obj

            if not shp_file:
                return {
                    'success': False,
                    'message': 'Missing .shp file',
                    'errors': ['No shapefile (.shp) found in upload'],
                    'feature_count': 0
                }

            # Create a temporary directory
            temp_dir = tempfile.mkdtemp()

            try:
                # Base name from the shp file
                base_name = os.path.splitext(shp_file.name)[0]

                # Save all files
                shp_path = os.path.join(temp_dir, f"{base_name}.shp")
                with open(shp_path, 'wb') as f:
                    for chunk in shp_file.chunks():
                        f.write(chunk)

                if shx_file:
                    shx_path = os.path.join(temp_dir, f"{base_name}.shx")
                    with open(shx_path, 'wb') as f:
                        for chunk in shx_file.chunks():
                            f.write(chunk)

                if dbf_file:
                    dbf_path = os.path.join(temp_dir, f"{base_name}.dbf")
                    with open(dbf_path, 'wb') as f:
                        for chunk in dbf_file.chunks():
                            f.write(chunk)

                if prj_file:
                    prj_path = os.path.join(temp_dir, f"{base_name}.prj")
                    with open(prj_path, 'wb') as f:
                        for chunk in prj_file.chunks():
                            f.write(chunk)

                # Read the shapefile
                gdf = gpd.read_file(shp_path)

                # Process the GeoDataFrame
                return self._process_geodataframe(gdf)

            finally:
                # Clean up
                try:
                    shutil.rmtree(temp_dir)
                except:
                    pass

        except Exception as e:
            logger.error(f"Error processing shapefile components: {str(e)}", exc_info=True)
            return {
                'success': False,
                'message': f'Error processing shapefile: {str(e)}',
                'errors': [str(e)],
                'feature_count': 0
            }

    def process_geopackage(self, gpkg_file):
        """
        Process a GeoPackage (.gpkg) file directly using GeoPandas
        """
        try:
            import tempfile
            import os
            import geopandas as gpd
            import json

            with tempfile.NamedTemporaryFile(suffix='.gpkg', delete=False) as tmp_file:
                for chunk in gpkg_file.chunks():
                    tmp_file.write(chunk)
                gpkg_path = tmp_file.name

            try:
                gdf = gpd.read_file(gpkg_path, driver='GPKG')
                return self._process_geodataframe(gdf)
            finally:
                try:
                    os.unlink(gpkg_path)
                except:
                    pass

        except Exception as e:
            logger.error(f"Error processing GeoPackage: {str(e)}", exc_info=True)
            return {
                'success': False,
                'message': f'Error processing GeoPackage: {str(e)}',
                'errors': [str(e)],
                'feature_count': 0
            }

    def process_shapefile_from_zip(self, shapefile):
        """
        Process shapefile from a zip file (legacy support)
        """
        try:
            import tempfile
            import os
            import geopandas as gpd
            import json
            import zipfile
            import shutil

            # Save zip to temp file
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp_file:
                for chunk in shapefile.chunks():
                    tmp_file.write(chunk)
                zip_path = tmp_file.name

            # Create temp directory for extraction
            extract_dir = tempfile.mkdtemp()

            try:
                # Extract the zip
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    zip_ref.extractall(extract_dir)

                # Find the .shp file
                shp_files = []
                for file in os.listdir(extract_dir):
                    if file.lower().endswith('.shp'):
                        shp_files.append(os.path.join(extract_dir, file))

                if not shp_files:
                    return {
                        'success': False,
                        'message': 'No .shp file found in zip',
                        'errors': ['Zip file must contain a .shp file'],
                        'feature_count': 0
                    }

                # Read the shapefile
                gdf = gpd.read_file(shp_files[0])

                # Process the GeoDataFrame
                return self._process_geodataframe(gdf)

            finally:
                # Clean up
                try:
                    os.unlink(zip_path)
                except:
                    pass
                try:
                    shutil.rmtree(extract_dir)
                except:
                    pass

        except Exception as e:
            logger.error(f"Error processing shapefile from zip: {str(e)}", exc_info=True)
            return {
                'success': False,
                'message': f'Error processing shapefile: {str(e)}',
                'errors': [str(e)],
                'feature_count': 0
            }

    def _process_geodataframe(self, gdf):
        """
        Common GeoDataFrame processing logic
        """
        import json
        import numpy as np
        from shapely.validation import make_valid

        if gdf.empty:
            return {
                'success': False,
                'message': 'Shapefile contains no features',
                'errors': ['No valid features found in shapefile'],
                'feature_count': 0
            }

        # Transform to system CRS if needed
        if hasattr(settings, 'CRS') and settings.CRS:
            try:
                gdf.to_crs(settings.CRS, inplace=True)
            except:
                logger.warning("Could not transform CRS, keeping original")

        # Store original CRS
        original_crs = gdf.crs
        logger.info(f"Original CRS: {original_crs}")

        # Log geometry types
        geom_types = gdf.geometry.type.value_counts()
        logger.info(f"Geometry types: {dict(geom_types)}")

        # Filter to polygon geometries
        polygon_mask = gdf.geometry.type.isin(['Polygon', 'MultiPolygon'])
        if not polygon_mask.any():
            return {
                'success': False,
                'message': 'No Polygon or MultiPolygon geometries found',
                'errors': ['Shapefile contains no polygon geometries'],
                'feature_count': 0
            }

        gdf = gdf[polygon_mask].copy()

        # Validate geometries (minimal fixing)
        invalid_count = 0
        fixed_count = 0
        warnings = []

        for idx, row in gdf.iterrows():
            geom = row.geometry
            if geom is None or geom.is_empty:
                invalid_count += 1
                continue

            if not geom.is_valid:
                try:
                    geom = make_valid(geom)
                    fixed_count += 1
                    gdf.at[idx, 'geometry'] = geom
                except:
                    invalid_count += 1

        # Remove any remaining invalid geometries
        gdf = gdf[~gdf.geometry.is_empty & gdf.geometry.is_valid].copy()

        if gdf.empty:
            return {
                'success': False,
                'message': 'No valid geometries after processing',
                'errors': ['All geometries were invalid'],
                'feature_count': 0
            }

        # Add warnings
        if invalid_count > 0:
            warnings.append(f"Skipped {invalid_count} invalid geometries")
        if fixed_count > 0:
            warnings.append(f"Fixed {fixed_count} invalid geometries")

        # Convert to GeoJSON with safe serialization
        import pandas as pd
        for col in gdf.select_dtypes(include=['datetime64', 'datetimetz']).columns:
            gdf[col] = gdf[col].astype(str)
        for col in gdf.select_dtypes(include=['object']).columns:
            try:
                gdf[col] = gdf[col].apply(
                    lambda x: str(x) if isinstance(x, (pd.Timestamp, pd.Period)) else x
                )
            except Exception:
                pass
        geojson_str = gdf.to_json()
        geojson = json.loads(geojson_str)

        # Add CRS info
        if original_crs:
            geojson['crs'] = {
                'type': 'name',
                'properties': {
                    'name': original_crs.to_string()
                }
            }

        return {
            'success': True,
            'message': 'Shapefile processed successfully',
            'feature_count': len(gdf),
            'geojson': geojson,
            'warnings': warnings
        }

    def save_shapefile_components(self, proposal, files, result):
        """
        Save shapefile components to the database
        """
        # If it's a zip upload, we need to save the zip file
        if 'shapefile' in files:
            shapefile = files['shapefile']
            shapefile.seek(0)
            ShapefileDocument.objects.create(
                proposal=proposal,
                _file=shapefile,
                name=f"Shapefile Upload - {shapefile.name}",
                input_name=shapefile.name,
                can_delete=True,
                can_hide=True,
                hidden=False
            )
        else:
            # Save individual components
            base_name = None
            for key, file_obj in files.items():
                if key.endswith('.shp') or key == 'shp':
                    base_name = os.path.splitext(file_obj.name)[0]
                    break

            if base_name:
                for key, file_obj in files.items():
                    file_obj.seek(0)
                    extension = os.path.splitext(file_obj.name)[1] or f".{key}"
                    doc_name = f"{base_name}{extension}"

                    ShapefileDocument.objects.create(
                        proposal=proposal,
                        _file=file_obj,
                        name=f"Shapefile Component - {doc_name}",
                        input_name=doc_name,
                        can_delete=True,
                        can_hide=True,
                        hidden=False
                    )

    def delete_existing_shapefile(self, proposal):
        """Delete existing shapefile documents and clear related fields"""
        try:
            existing_docs = ShapefileDocument.objects.filter(proposal=proposal)
            for doc in existing_docs:
                if doc._file:
                    doc._file.delete(save=False)
                doc.delete()
            logger.info(f"Deleted {existing_docs.count()} existing shapefile(s) for proposal {proposal.id}")
        except Exception as e:
            logger.error(f"Error deleting existing shapefile: {str(e)}")


class DeleteShapefileView(APIView):
    """API endpoint for deleting shapefile"""

    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        """Delete shapefile for a proposal"""
        try:
            # Get proposal instance
            try:
                proposal = Proposal.objects.get(id=pk)
            except Proposal.DoesNotExist:
                return Response(
                    {'error': f'Proposal with ID {pk} not found'},
                    status=status.HTTP_404_NOT_FOUND
                )

             # TODO - any user can process other user's proposals - if they have correct Group permissions
#            # Check permissions
#            if not request.user.is_superuser and proposal.submitter != request.user.id:
#                return Response(
#                    {'error': 'You do not have permission to modify this proposal'},
#                    status=status.HTTP_403_FORBIDDEN
#                )

            # Delete shapefile documents
            shapefile_docs = ShapefileDocument.objects.filter(proposal=proposal)
            for doc in shapefile_docs:
                if doc._file:
                    doc._file.delete(save=False)
                doc.delete()

            # Clear proposal geometry fields
            proposal.shapefile_json = None
            proposal.geojson_data_hist = None
            proposal.geojson_data_processed = None
            proposal.geojson_data_processed_iters = None
            proposal.save()

            # Serialize and return the updated proposal
            serializer = ProposalSerializer(proposal, context={'request': request})

            return Response({
                'success': True,
                'message': 'Shapefile deleted successfully',
                'proposal': serializer.data
            })

        except Exception as e:
            logger.error(f"Error deleting shapefile: {str(e)}", exc_info=True)
            return Response(
                {'error': f'Error deleting shapefile: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class DownloadShapefileView(APIView):
    """API endpoint for downloading the uploaded shapefile"""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            proposal = Proposal.objects.get(id=pk)
        except Proposal.DoesNotExist:
            return Response(
                {'error': f'Proposal with ID {pk} not found'},
                status=status.HTTP_404_NOT_FOUND
            )

        doc = proposal.shapefile_documents.last()
        if not doc or not doc._file:
            return Response(
                {'error': 'No shapefile found'},
                status=status.HTTP_404_NOT_FOUND
            )

        file_path = doc._file.path
        file_name = doc.input_name or 'shapefile.zip'

        with open(file_path, 'rb') as f:
            response = HttpResponse(f.read(), content_type='application/zip')
            response['Content-Disposition'] = f'attachment; filename="{file_name}"'
            return response


class MergePolygonView(APIView):
    """
    POST: Receive merged polygon GeoJSON and return it for inspection.
    Optional: save to a temporary table.
    """
    permission_classes = [IsAuthenticated]  # or whatever fits your project

    def post(self, request):
        data = request.data
        polygon_ids = data.get('polygon_ids', [])
        merged_geojson = data.get('merged_geojson')

        if not polygon_ids or len(polygon_ids) != 2:
            return Response({'error': 'Two polygon IDs required'}, status=status.HTTP_400_BAD_REQUEST)
        if not merged_geojson:
            return Response({'error': 'Missing merged_geojson'}, status=status.HTTP_400_BAD_REQUEST)

        # Optional: Validate that the GeoJSON is a valid geometry
        try:
            #geom = GEOSGeometry(json.dumps(merged_geojson))  # converts to GEOS
            geom = GEOSGeometry(json.dumps(merged_geojson['geometry']))

            shapely_geom = wkt.loads(geom.wkt)
            gdf = gpd.GeoDataFrame(geometry=[shapely_geom], crs='EPSG:4326')
            #gdf.to_crs(settings.CRS_GDA94)
            #plot_gdf(gdf.to_crs(settings.CRS_GDA94))

            #from silrec.utils.helper import polygons_to_gdf
            #plot_gdf(polygons_to_gdf(polygon_ids))
            #plot_gdf(polygons_to_gdf([458402, 424215]))
#

        except Exception as e:
            return Response({'error': f'Invalid geometry: {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)

        # If you want to save it to the database, create a model (see step 2)
        # merged = MergedPolygon.objects.create(
        #     polygon1_id=polygon_ids[0],
        #     polygon2_id=polygon_ids[1],
        #     merged_geometry=geom
        # )
        # return Response({'id': merged.id, 'geometry': merged_geojson})

        # For simple inspection, just return the geometry
        #import ipdb; ipdb.set_trace()
        return Response({
            'polygon_ids': polygon_ids,
            'merged_geojson': merged_geojson,
            'message': 'Merge received successfully'
        })


class SaveMergedGeometryView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            proposal = Proposal.objects.get(id=pk)
        except Proposal.DoesNotExist:
            return Response({'error': 'Proposal not found'}, status=404)

        # Permission check
        if not request.user.is_superuser and proposal.submitter != request.user.id:
            return Response({'error': 'Permission denied'}, status=403)

        data = request.data
        updated_geojson = data.get('updated_geojson')
        original_ids = data.get('original_polygon_ids')
        merged_id = data.get('merged_polygon_id')

        if not updated_geojson:
            return Response({'error': 'Missing updated_geojson'}, status=400)

        # Save to proposal
        proposal.geojson_data_processed = updated_geojson
        proposal.save()

        # Optionally log the merge event (could store in another model)
        # For now, just return success

        # Serialize updated proposal
        serializer = ProposalSerializer(proposal, context={'request': request})
        return Response({'success': True, 'proposal': serializer.data})


class SaveCutGeometryView(APIView):
    """
    POST: Save cut geometry results to the proposal's geojson_data_processed field
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            proposal = Proposal.objects.get(id=pk)
        except Proposal.DoesNotExist:
            return Response({'error': 'Proposal not found'}, status=status.HTTP_404_NOT_FOUND)

        # Permission check
        if not request.user.is_superuser and proposal.submitter != request.user.id:
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)

        data = request.data
        updated_geojson = data.get('updated_geojson')
        original_polygon_ids = data.get('original_polygon_ids', [])
        new_polygon_ids = data.get('new_polygon_ids', [])
        cut_line = data.get('cut_line', [])

        if not updated_geojson:
            return Response({'error': 'Missing updated_geojson'}, status=status.HTTP_400_BAD_REQUEST)

        # Validate the GeoJSON
        try:
            # Optional: Validate geometry structure
            if not isinstance(updated_geojson, dict) or 'features' not in updated_geojson:
                return Response({'error': 'Invalid GeoJSON format'}, status=status.HTTP_400_BAD_REQUEST)

            # Save to proposal
            proposal.geojson_data_processed = updated_geojson
            proposal.save()

            # Log the cut operation (you can expand this to a separate log model if needed)
            logger.info(f"Cut operation saved for proposal {proposal.id}. "
                       f"Original polygons: {original_polygon_ids}, "
                       f"New polygons: {new_polygon_ids}")

            # Serialize updated proposal
            from silrec.components.proposals.serializers import ProposalSerializer
            serializer = ProposalSerializer(proposal, context={'request': request})

            return Response({
                'success': True,
                'message': 'Cut geometry saved successfully',
                'proposal': serializer.data,
                'original_polygon_ids': original_polygon_ids,
                'new_polygon_ids': new_polygon_ids
            })

        except Exception as e:
            logger.error(f"Error saving cut geometry: {str(e)}", exc_info=True)
            return Response(
                {'error': f'Error saving cut geometry: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class ProcessShapefileView(APIView):
    """API endpoint for processing an uploaded shapefile with sliver removal"""

    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        """Handle shapefile processing request"""
        try:
            # Validate request data
            serializer = ShapefileProcessRequestSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {'error': 'Invalid request', 'details': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST
                )

            threshold = serializer.validated_data['threshold']
            user_id = serializer.validated_data['user_id']
            proposal_id = serializer.validated_data['proposal_id']
            merge_decisions = serializer.validated_data.get('merge_decisions') or {}
            review_snapshot = serializer.validated_data.get('review_snapshot') or {}

            # Verify user matches authenticated user
            if request.user.id != user_id and not request.user.is_superuser:
                return Response(
                    {'error': 'User ID mismatch'},
                    status=status.HTTP_403_FORBIDDEN
                )

            # Get proposal instance
            try:
                proposal = Proposal.objects.get(id=proposal_id)
            except Proposal.DoesNotExist:
                return Response(
                    {'error': f'Proposal with ID {proposal_id} not found'},
                    status=status.HTTP_404_NOT_FOUND
                )

             # TODO - any user can process other user's proposals - if they have correct Group permissions
#            # Check permissions
#            if not request.user.is_superuser and proposal.submitter != request.user.id:
#                return Response(
#                    {'error': 'You do not have permission to modify this proposal'},
#                    status=status.HTTP_403_FORBIDDEN
#                )

            # Check if shapefile exists
            if not proposal.shapefile_json:
                return Response(
                    {'error': 'No shapefile has been uploaded for this proposal'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Global lock: only one proposal may be processed at a time
            locked_by_id, locked_by_lodgement = _get_processing_lock_info(
                exclude_proposal_id=proposal.id
            )
            if locked_by_id is not None:
                return Response(
                    {'error': f'Not permitted — locked by proposal {locked_by_lodgement}'},
                    status=status.HTTP_423_LOCKED
                )

            # Update processing status to indicate shapefile processing
            proposal.processing_status = Proposal.PROCESSING_STATUS_PROCESSING_SHAPEFILE
            proposal.save()

            # Process the shapefile with the given threshold
            result = self.process_shapefile_with_threshold(proposal, threshold, user_id, merge_decisions, review_snapshot)

            if not result['success']:
                return Response(
                    {'error': result['message'], 'details': result.get('errors', [])},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Save the processed geometries to the proposal
#            proposal.geojson_data_processed = result['processed_geometries']
#            proposal.save()

            # Create a processing log entry (optional)
            logger.info(f"Shapefile processed for proposal {proposal_id} with threshold {threshold} by user {user_id}")

            # Serialize and return the updated proposal
            proposal_serializer = ProposalSerializer(proposal, context={'request': request})

            response_data = {
                'success': True,
                'message': f'Shapefile processed successfully with threshold {threshold}. {result["feature_count"]} features processed.',
                'proposal': proposal_serializer.data,
                'feature_count_orig': result['feature_count_orig'],
                'feature_count': result['feature_count'],
                'warnings': result.get('warnings', []),
                'dump_info': result.get('dump_info', {}),
                'savepoint_info': result.get('savepoint_info'),
                'processing_run_id': result.get('processing_run_id', 0),
                'method': 'savepoint' if result.get('savepoint_info') else 'pgdump',
            }

            return Response(response_data)

        except Exception as e:
            logger.error(f"Error processing shapefile: {str(e)}", exc_info=True)
            return Response(
                {'error': f'Error processing shapefile: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def _cleanup_old_dumps(self):
        import os, glob
        try:
            base_path = os.path.join(settings.BASE_DIR, settings.SHAPEFILE_PROCESSING_STORE, 'archive')
            if not os.path.isdir(base_path):
                return
            keep = int(settings.SHAPEFILE_EXPORT_KEEP)
            pattern = os.path.join(base_path, 'silrec_db_pid_*.dump')
            files = sorted(glob.glob(pattern), key=os.path.getmtime)
            if len(files) > keep:
                for fpath in files[:-keep]:
                    try:
                        os.remove(fpath)
                    except OSError:
                        pass
        except Exception as e:
            logger.error(f"Error cleaning up old dump files: {e}", exc_info=True)

    def _run_pg_dump(self, proposal, user_id, threshold):
        import subprocess
        import uuid
        import os
        import shutil
        from urllib.parse import urlparse
        from silrec.components.proposals.models import ShapefileProcessing

        self._cleanup_old_dumps()

        db_url = settings.DATABASES['default'].get('DATABASE_URL') or os.environ.get('DATABASE_URL', '')
        parsed = urlparse(db_url)

        host = parsed.hostname or 'localhost'
        port = str(parsed.port or 5432)
        db_user = parsed.username or 'dev'
        db_name = parsed.path.lstrip('/') if parsed.path else 'silrec_db'

        dump_filename = f"silrec_db_pid_{proposal.id}.dump"
        store_path = os.path.join(settings.BASE_DIR, settings.SHAPEFILE_PROCESSING_STORE)
        archive_path = os.path.join(store_path, 'archive')
        os.makedirs(store_path, exist_ok=True)
        os.makedirs(archive_path, exist_ok=True)
        dump_filepath = os.path.join(store_path, dump_filename)

        # Archive ALL existing dump files so only the new one remains in the store
        import glob, datetime as dt
        existing_dumps = sorted(glob.glob(os.path.join(store_path, 'silrec_db_pid_*.dump')))
        for old_filepath in existing_dumps:
            old_pid = old_filepath.split('_pid_')[1].split('.')[0] if '_pid_' in old_filepath else 'unknown'
            if old_filepath == dump_filepath:
                ts = dt.datetime.now().strftime('%Y%m%d_%H%M%S')
                archived_name = f"silrec_db_pid_{proposal.id}_{ts}.dump"
                archived_path = os.path.join(archive_path, archived_name)
                shutil.move(old_filepath, archived_path)
                if not os.path.isfile(archived_path):
                    msg = f"Failed to archive previous dump to {archived_path}"
                    logger.error(msg)
                    raise RuntimeError(msg)
                logger.info(f"Archived previous dump for proposal {proposal.id} to {archived_path}")
            else:
                ts = dt.datetime.now().strftime('%Y%m%d_%H%M%S')
                archived_name = f"silrec_db_pid_{old_pid}_{ts}.dump"
                archived_path = os.path.join(archive_path, archived_name)
                shutil.move(old_filepath, archived_path)
                if not os.path.isfile(archived_path):
                    msg = f"Failed to archive dump {old_filepath} to {archived_path}"
                    logger.error(msg)
                    raise RuntimeError(msg)
                logger.info(f"Archived stale dump for proposal {old_pid} to {archived_path}")

        cmd = [
            'pg_dump',
            '-h', host,
            '-p', port,
            '-U', db_user,
            '-d', db_name,
            '-Fc',
            '-f', dump_filepath,
        ]
        for table in settings.AFFECTED_TABLES:
            cmd.extend(['-t', table])

        sub_env = os.environ.copy()
        if parsed.password:
            sub_env['PGPASSWORD'] = parsed.password

        logger.info(' '.join(cmd))
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300, env=sub_env)

        if result.returncode != 0:
            msg = f"pg_dump failed (return code {result.returncode}): {result.stderr}"
            logger.error(msg)
            raise RuntimeError(msg)

        if not os.path.exists(dump_filepath):
            msg = f"pg_dump file not found at {dump_filepath}"
            logger.error(msg)
            raise RuntimeError(msg)

        dump_size = os.path.getsize(dump_filepath)
        if dump_size == 0:
            msg = f"pg_dump file is empty at {dump_filepath}"
            logger.error(msg)
            raise RuntimeError(msg)

        import subprocess as sp_validate
        pg_restore_result = sp_validate.run(
            ['pg_restore', '--list', dump_filepath],
            capture_output=True, text=True, timeout=60,
        )
        if pg_restore_result.returncode != 0:
            msg = f"pg_dump file validation failed (pg_restore --list returned {pg_restore_result.returncode}): {pg_restore_result.stderr}"
            logger.error(msg)
            raise RuntimeError(msg)

        processing_run = ShapefileProcessing.objects.create(
            proposal=proposal,
            user_id=user_id,
            threshold=threshold,
            dump_file=os.path.join(settings.BASE_DIR, settings.SHAPEFILE_PROCESSING_STORE, dump_filename),
            dump_filename=dump_filename,
            dump_size_bytes=dump_size,
        )
        processing_run.mark_completed()

        dump_info = {
            'dump_filename': dump_filename,
            'dump_size_bytes': dump_size,
            'dump_file': dump_filepath,
        }
        logger.info(f'pg_dump file export - successful: {dump_filename}')

        return processing_run, dump_info

    def process_shapefile_with_threshold(self, proposal, threshold, user_id, merge_decisions=None, review_snapshot=None):
        """
        Process shapefile with sliver removal based on threshold.
        Runs pg_dump before processing to capture a pre-processing snapshot.

        merge_decisions: optional dict of sliver key -> neighbour key / 'skip'
        from the identify stage (see sliver_merge.find_and_merge).

        review_snapshot: optional pre-merge review data (prompted/auto_mergeable/
        contexts) captured at review time, stored for the read-only post-processing view.
        """
        merge_decisions = merge_decisions or {}
        # Prefer the explicitly-passed snapshot, otherwise fall back to the one
        # captured at identify time (the process request no longer ships the
        # large pre-merge geometry).
        review_snapshot = review_snapshot or (proposal.sliver_review_snapshot or {})
        # Restore the full saved decision map (and remembered 'no-merge' keys),
        # then overlay the new user decisions.
        saved = dict(proposal.sliver_merge_decisions or {})
        for key in (proposal.skipped_sliver_keys or []):
            saved.setdefault(key, 'skip')
        merge_decisions = {**saved, **merge_decisions}
        try:
            from django.db import transaction, DatabaseError
            from silrec.components.proposals.models import ShapefileProcessingRun, SavepointRecord, AuditLog, ShapefileProcessing

            if not proposal.shapefile_json or not proposal.shapefile_json.get('features'):
                return {
                    'success': False,
                    'message': 'No valid features found in shapefile',
                    'errors': ['Shapefile contains no features']
                }

            # pg_dump export before processing (best-effort snapshot)
            # OR savepoint backup — controlled by REVERT_PGDUMP / REVERT_SAVEPOINT
            from django.conf import settings as dj_settings

            if dj_settings.REVERT_SAVEPOINT:
                ssm = ShapefileSliversMerger(
                    proposal_id=proposal.id, threshold=threshold, user_id=user_id
                )
                savepoint_checksums = ssm.create_savepoint()
                # Also run pg_dump as a precautionary secondary backup
                try:
                    processing_run, dump_info = self._run_pg_dump(proposal, user_id, threshold)
                except Exception as dump_err:
                    logger.warning('Secondary pg_dump failed (savepoint is the primary): %s', dump_err)
                    processing_run, dump_info = None, None
            else:
                processing_run, dump_info = self._run_pg_dump(proposal, user_id, threshold)
                ssm = ShapefileSliversMerger(proposal_id=proposal.id, threshold=threshold, user_id=user_id)
            try:
                list_state = ssm.create_gdf(merge_decisions=merge_decisions)

                geom_data = ssm.prep_proposal_data(list_state)

                proposal.geojson_data_processed = json.loads(
                    list_state[0]['GDF_RESULT_COMBINED'].to_crs(settings.CRS).to_json()
                )
                proposal.geojson_data_hist = json.loads(
                    list_state[0]['GDF_HIST'].to_crs(settings.CRS).to_json()
                )
                proposal.geojson_data_processed_iters = geom_data
                proposal.save()

                # Persist the full decision map (and derived skip keys) so every
                # choice — merge target or "do not merge" — is remembered on
                # subsequent identify/process runs, plus the review snapshot for
                # the read-only post-processing view.
                Proposal.objects.filter(pk=proposal.id).update(
                    sliver_merge_decisions=dict(merge_decisions),
                    skipped_sliver_keys=sorted(
                        k for k, v in merge_decisions.items() if v == 'skip'
                    ),
                    sliver_review_snapshot=dict(review_snapshot),
                )

            except Exception as e:
                logger.error(f"Error during shapefile processing: {str(e)}")
                raise

            warnings = []
            feature_count = len(proposal.geojson_data_processed['features'])
            feature_count_orig = len(proposal.shapefile_json['features'])
            warnings.append(f"Processed {feature_count} features with threshold {threshold}")

            return {
                'success': True,
                'message': 'Shapefile processed successfully',
                'feature_count_orig': feature_count_orig,
                'feature_count': feature_count,
                'warnings': warnings,
                'processing_run_id': processing_run.id if processing_run else 0,
                'dump_info': dump_info,
                'savepoint_info': {
                    'method': 'savepoint',
                    'checksums': savepoint_checksums,
                } if dj_settings.REVERT_SAVEPOINT else None,
            }

        except DatabaseError as e:
            logger.error(f"Database error in process_shapefile_with_threshold: {str(e)}", exc_info=True)
            return {
                'success': False,
                'message': 'Database error processing shapefile geometries',
                'errors': [str(e)]
            }
        except Exception as e:
            logger.error(f"Error in process_shapefile_with_threshold: {str(e)}", exc_info=True)
            return {
                'success': False,
                'message': 'Error processing shapefile geometries',
                'errors': [str(e)]
            }

class IdentifySliversView(APIView):
    """API endpoint for the initial (identify) stage of shapefile processing.

    Reports the slivers that would be merged, flagging the subset that require
    a user decision (ObjectiveLkp.auto_merge=False AND cut from a historical
    polygon). Read-only: no database writes are performed.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        try:
            serializer = ShapefileProcessRequestSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    {'error': 'Invalid request', 'details': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            threshold = serializer.validated_data['threshold']
            user_id = serializer.validated_data['user_id']
            proposal_id = serializer.validated_data['proposal_id']

            if request.user.id != user_id and not request.user.is_superuser:
                return Response(
                    {'error': 'User ID mismatch'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            try:
                proposal = Proposal.objects.get(id=proposal_id)
            except Proposal.DoesNotExist:
                return Response(
                    {'error': f'Proposal with ID {proposal_id} not found'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if not proposal.shapefile_json:
                return Response(
                    {'error': 'No shapefile has been uploaded for this proposal'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Global lock (same rule as processing)
            locked_by_id, locked_by_lodgement = _get_processing_lock_info(
                exclude_proposal_id=proposal.id
            )
            if locked_by_id is not None:
                return Response(
                    {'error': f'Not permitted — locked by proposal {locked_by_lodgement}'},
                    status=status.HTTP_423_LOCKED,
                )

            ssm = ShapefileSliversMerger(
                proposal_id=proposal.id, threshold=threshold, user_id=user_id
            )
            review = ssm.identify_slivers_for_review(
                saved_decisions=proposal.sliver_merge_decisions or {},
            )

            # Optionally persist the pre-merge review snapshot so the read-only
            # post-processing view can reconstruct what the user saw (the
            # historical polygons change after processing, so identify cannot be
            # re-run afterwards). Controlled by an explicit flag so the identify
            # stage stays read-only by default.
            if request.data.get('store_snapshot'):
                Proposal.objects.filter(pk=proposal.id).update(
                    sliver_review_snapshot={
                        'prompted': review['prompted'],
                        'auto_mergeable': review['auto_mergeable'],
                        'contexts': review['contexts'],
                    }
                )

            return Response({
                'success': True,
                'proposal_id': proposal.id,
                'threshold': threshold,
                'total_slivers': review['total_slivers'],
                'auto_merge_slivers': review['auto_merge_slivers'],
                'remembered_skipped': review['remembered_skipped'],
                'prompted': review['prompted'],
                'auto_mergeable': review['auto_mergeable'],
                'contexts': review['contexts'],
            })

        except Exception as e:
            logger.error(f"Error identifying slivers: {str(e)}", exc_info=True)
            return Response(
                {'error': f'Error identifying slivers: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class SaveSliverDecisionsView(APIView):
    """Persist the user's sliver merge decisions WITHOUT running processing.

    Lets the user close the review and come back later with their decisions
    remembered (restored via saved_decision on the next identify call).
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        try:
            user_id = request.data.get('user_id')
            proposal_id = request.data.get('proposal_id')
            merge_decisions = request.data.get('merge_decisions') or {}

            if user_id is None or proposal_id is None:
                return Response(
                    {'error': 'user_id and proposal_id are required'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if request.user.id != user_id and not request.user.is_superuser:
                return Response(
                    {'error': 'User ID mismatch'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            try:
                proposal = Proposal.objects.get(id=proposal_id)
            except Proposal.DoesNotExist:
                return Response(
                    {'error': f'Proposal with ID {proposal_id} not found'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Persist the full decision map and derived skip keys (no processing).
            Proposal.objects.filter(pk=proposal.id).update(
                sliver_merge_decisions=dict(merge_decisions),
                skipped_sliver_keys=sorted(
                    k for k, v in merge_decisions.items() if v == 'skip'
                ),
            )

            return Response({
                'success': True,
                'proposal_id': proposal.id,
                'saved': len(merge_decisions),
            })

        except Exception as e:
            logger.error(f"Error saving sliver decisions: {str(e)}", exc_info=True)
            return Response(
                {'error': f'Error saving sliver decisions: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class SliverReviewView(APIView):
    """Read-only post-processing view.

    Returns the stored pre-merge review snapshot (with each sliver's saved
    decision) plus the post-merge geometry per iteration, for a side-by-side
    pre/post comparison after processing has completed.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        try:
            user_id = request.data.get('user_id')
            proposal_id = request.data.get('proposal_id')

            if user_id is None or proposal_id is None:
                return Response(
                    {'error': 'user_id and proposal_id are required'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if request.user.id != user_id and not request.user.is_superuser:
                return Response(
                    {'error': 'User ID mismatch'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            try:
                proposal = Proposal.objects.get(id=proposal_id)
            except Proposal.DoesNotExist:
                return Response(
                    {'error': f'Proposal with ID {proposal_id} not found'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            snapshot = proposal.sliver_review_snapshot or {}
            decisions = proposal.sliver_merge_decisions or {}

            # Overlay the final saved decision onto each prompted sliver.
            prompted = snapshot.get('prompted', []) or []
            for c in prompted:
                key = (c.get('sliver') or {}).get('key')
                c['saved_decision'] = decisions.get(key) if key else None

            return Response({
                'success': True,
                'proposal_id': proposal.id,
                'prompted': prompted,
                'auto_mergeable': snapshot.get('auto_mergeable', []) or [],
                'contexts': snapshot.get('contexts', {}) or {},
                'processed_iters': self._extract_processed_iters(proposal),
            })

        except Exception as e:
            logger.error(f"Error loading sliver review: {str(e)}", exc_info=True)
            return Response(
                {'error': f'Error loading sliver review: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _extract_processed_iters(self, proposal):
        """Extract per-iteration post-merge polygon geometries (EPSG:4326)."""
        iters = proposal.geojson_data_processed_iters or {}
        result = {}
        for key, value in iters.items():
            if not str(key).startswith('geometry_'):
                continue
            iter_num = str(key).replace('geometry_', '')
            if not isinstance(value, dict):
                continue
            features = value.get('features', []) or []
            result[iter_num] = [
                {
                    'geometry': f.get('geometry'),
                    'properties': f.get('properties', {}),
                }
                for f in features
                if isinstance(f, dict) and f.get('geometry')
            ]
        return result


class AreaReconciliationView(APIView):
    """Reverse out the original (pre-cut) area of historical polygons touched by
    a proposal's shapefile processing, and verify area conservation against the
    current polygon/cohort/assign_cht_to_ply tables."""

    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        try:
            proposal_id = request.data.get('proposal_id')
            user_id = request.data.get('user_id')

            if proposal_id is None:
                return Response(
                    {'error': 'proposal_id is required'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if user_id is not None and request.user.id != user_id and not request.user.is_superuser:
                return Response(
                    {'error': 'User ID mismatch'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            try:
                proposal = Proposal.objects.get(id=proposal_id)
            except Proposal.DoesNotExist:
                return Response(
                    {'error': f'Proposal with ID {proposal_id} not found'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            from silrec.utils.area_reconciliation import reverse_out_original_area
            rows = reverse_out_original_area(proposal)

            passed = sum(1 for r in rows if r['pass'] is True)
            failed = sum(1 for r in rows if r['pass'] is False)
            unchecked = sum(1 for r in rows if r['pass'] is None)

            return Response({
                'success': True,
                'proposal_id': proposal.id,
                'rows': rows,
                'summary': {
                    'total_originals': len(rows),
                    'passed': passed,
                    'failed': failed,
                    'unchecked': unchecked,
                },
            })

        except Exception as e:
            logger.error(f"Error computing area reconciliation: {str(e)}", exc_info=True)
            return Response(
                {'error': f'Error computing area reconciliation: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ShapefileReportView(APIView):
    """Generate a .docx report of the initial (pre-cut) and final (post-cut)
    state of the polygon, assign_cht_to_ply and cohort tables for a processed
    shapefile, with labelled geometry maps."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        try:
            proposal = Proposal.objects.get(id=pk)
        except Proposal.DoesNotExist:
            return Response(
                {'error': f'Proposal with ID {pk} not found'},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            from silrec.utils.shapefile_report import generate_shapefile_report
            buf = generate_shapefile_report(proposal)
        except Exception as e:
            logger.error(f'Error generating shapefile report: {e}', exc_info=True)
            return Response(
                {'error': f'Error generating shapefile report: {e}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response = HttpResponse(
            buf.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        response['Content-Disposition'] = (
            f'attachment; filename="proposal_{proposal.id}_shapefile_report.docx"'
        )
        return response


class RevertShapefileProcessingView(APIView):
    """API endpoint for reverting shapefile processing by restoring a pg_dump"""

    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        """Handle shapefile processing revert request"""
        try:
            from silrec.components.proposals.serializers import ShapefileRestoreRequestSerializer

            serializer = ShapefileRestoreRequestSerializer(data=request.data)
            if not serializer.is_valid():
                logger.warning(
                    f"Revert request validation failed: {serializer.errors}"
                )
                return Response(
                    {'error': 'Invalid request', 'details': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST
                )

            user_id = serializer.validated_data.get('user_id')
            proposal_id = serializer.validated_data['proposal_id']

            # Check-only mode: frontend uses this to determine if Revert button is active.
            # No auth checks needed — just returns whether the dump file exists on disk.
            check_only = serializer.validated_data.get('check_only', False)
            store_path = os.path.join(settings.BASE_DIR, settings.SHAPEFILE_PROCESSING_STORE)
            expected_dump = f"silrec_db_pid_{proposal_id}.dump"
            expected_path = os.path.join(store_path, expected_dump)
            has_dump = os.path.exists(expected_path)

            if check_only:
                return Response({
                    'success': True,
                    'has_dump': has_dump,
                    'dump_filename': expected_dump if has_dump else None,
                })

            # Global lock: only the proposal in processing_shapefile may revert
            locked_by_id, locked_by_lodgement = _get_processing_lock_info(
                exclude_proposal_id=proposal_id
            )
            if locked_by_id is not None:
                return Response(
                    {'error': f'Not permitted — locked by proposal {locked_by_lodgement}'},
                    status=status.HTTP_423_LOCKED
                )

            logger.info(
                f"Revert requested for proposal {proposal_id} by user {user_id}"
            )

            if request.user.id != user_id and not request.user.is_superuser:
                logger.warning(
                    f"Revert denied: user {request.user.id} attempted to revert "
                    f"proposal {proposal_id} on behalf of user {user_id}"
                )
                return Response(
                    {'error': 'User ID mismatch'},
                    status=status.HTTP_403_FORBIDDEN
                )

            try:
                proposal = Proposal.objects.get(id=proposal_id)
            except Proposal.DoesNotExist:
                logger.error(
                    f"Revert failed: proposal {proposal_id} not found"
                )
                return Response(
                    {'error': f'Proposal with ID {proposal_id} not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
             # TODO - any user can process other user's proposals - if they have correct Group permissions
#            if not request.user.is_superuser and proposal.submitter != request.user.id:
#                logger.warning(
#                    f"Revert denied: user {request.user.id} does not own proposal {proposal_id}"
#                )
#                return Response(
#                    {'error': 'You do not have permission to modify this proposal'},
#                    status=status.HTTP_403_FORBIDDEN
#                )

            if not has_dump:
                if settings.REVERT_PGDUMP:
                    msg = (
                        f"Critical: dump file {expected_path} for proposal {proposal_id} "
                        f"does not exist. Aborting restore."
                    )
                    logger.critical(msg)
                    return Response(
                        {'error': msg},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                # savepoint mode: backup tables are the snapshot instead of dump file
                # so continue — revert_savepoint() will verify they exist

            dump_file = serializer.validated_data.get('dump_file')

            if settings.REVERT_SAVEPOINT:
                ssm = ShapefileSliversMerger(
                    proposal_id=proposal_id, threshold=5, user_id=user_id,
                    skip_shapefile=True
                )
                sv_result = ssm.revert_savepoint()

                if not sv_result.get('success', False):
                    return Response({
                        'success': False,
                        'error': 'Savepoint revert failed',
                        'details': sv_result,
                    }, status=status.HTTP_400_BAD_REQUEST)

                warnings_list = []

                proposal.refresh_from_db()
                proposal.processing_status = Proposal.PROCESSING_STATUS_DRAFT
                proposal.geojson_data_hist = None
                proposal.geojson_data_processed = None
                proposal.geojson_data_processed_iters = None
                proposal.save()

                proposal_serializer = ProposalSerializer(proposal, context={'request': request})
                return Response({
                    'success': True,
                    'message': 'Database reverted via savepoint. Data restored to pre-processing state.',
                    'proposal': proposal_serializer.data,
                    'verification': sv_result,
                    'method': 'savepoint',
                    'warnings': warnings_list,
                })

            # pg_restore path
            result = self.revert_shapefile_processing(proposal, user_id, dump_file)

            if result['success']:
                proposal.refresh_from_db()
                proposal.processing_status = Proposal.PROCESSING_STATUS_DRAFT
                proposal.geojson_data_hist = None
                proposal.geojson_data_processed = None
                proposal.geojson_data_processed_iters = None
                proposal.save()

            if not result['success']:
                logger.error(
                    f"Revert failed for proposal {proposal_id}: {result['message']}"
                )
                return Response(
                    {'error': result['message'], 'details': result.get('errors', [])},
                    status=status.HTTP_400_BAD_REQUEST
                )

            logger.info(
                f"Revert succeeded for proposal {proposal_id} "
                f"(restored from: {result.get('dump_info', {}).get('dump_filename', 'unknown')})"
            )

            proposal_serializer = ProposalSerializer(proposal, context={'request': request})

            response_data = {
                'success': True,
                'message': result['message'],
                'proposal': proposal_serializer.data,
                'dump_info': result.get('dump_info', {}),
                'warnings': result.get('warnings', []),
                'method': 'pgdump',
            }

            return Response(response_data)

        except Exception as e:
            logger.error(f"Error reverting shapefile processing: {str(e)}", exc_info=True)
            return Response(
                {'error': f'Error reverting shapefile processing: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def revert_shapefile_processing(self, proposal, user_id, dump_file=None):
        try:
            from django.core.management import call_command
            from io import StringIO

            logger.info(
                f"Starting pg_restore for proposal {proposal.id} "
                f"(dump_file={'auto' if not dump_file else dump_file})"
            )

            out = StringIO()

            kwargs = {'proposal_id': proposal.id, 'stdout': out, 'stderr': out}
            if dump_file:
                kwargs['dump_file'] = dump_file

            call_command('restore_shapefile_dump', **kwargs)

            output = out.getvalue()
            logger.info(
                f"pg_restore command output for proposal {proposal.id}: {output}"
            )

            proposal.refresh_from_db()

            processing = (
                ShapefileProcessing.objects
                .filter(proposal_id=proposal.id, status='completed')
                .order_by('-started_at')
                .first()
            )
            dump_info = {}
            if processing:
                dump_info = {
                    'dump_filename': processing.dump_filename,
                    'dump_size_bytes': processing.dump_size_bytes,
                    'restored_at': processing.restored_at.isoformat() if processing.restored_at else None,
                }
                logger.info(
                    f"Revert complete for proposal {proposal.id}: "
                    f"restored from {processing.dump_filename} "
                    f"({processing.dump_size_bytes} bytes)"
                )

            return {
                'success': True,
                'message': f'Data restored successfully for proposal {proposal.id}',
                'dump_info': dump_info,
                'warnings': [],
            }

        except Exception as e:
            logger.error(
                f"Error in revert_shapefile_processing for proposal {proposal.id}: "
                f"{str(e)}", exc_info=True
            )
            return {
                'success': False,
                'message': f'Restore failed: {str(e)}',
                'errors': [str(e)],
            }

class ShapefileProcessingListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, proposal_id=None, *args, **kwargs):
        try:
            qs = ShapefileProcessing.objects.all()
            if proposal_id:
                qs = qs.filter(proposal_id=proposal_id)

            if not request.user.is_superuser:
                qs = qs.filter(user=request.user)

            qs = qs.order_by('-started_at')[:20]
            serializer = ShapefileProcessingSerializer(qs, many=True)
            return Response({'success': True, 'results': serializer.data})

        except Exception as e:
            logger.error(f"Error listing shapefile processings: {str(e)}")
            return Response(
                {'success': False, 'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
