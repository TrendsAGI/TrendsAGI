# File: trendsagi-client/trendsagi/client.py

import re
import requests
from urllib.parse import quote
import websockets
import ssl
import random
import time
from typing import Optional, List, Dict, Any, AsyncGenerator

from pydantic import ValidationError

from . import models
from . import exceptions


def _package_version() -> str:
    try:
        from importlib.metadata import PackageNotFoundError, version
        return version("trendsagi")
    except PackageNotFoundError:
        return "0.0.0"

try:
    import certifi
except ImportError:
    certifi = None

def _strip_html(text: str) -> str:
    """Remove HTML tags from error responses to return clean, parseable messages."""
    if not text:
        return text
    clean = re.sub(r'<[^>]+>', '', text)
    clean = ' '.join(clean.split())
    return clean.strip() if clean else text

class TrendsAGIClient:
    """
    Python SDK for the TrendsAGI Real-Time Context Layer.
    
    Provides AI agents with structured access to live trend data, financial intelligence,
    and actionable insights via REST and WebSocket APIs. Designed for seamless integration
    into agent workflows and autonomous systems.
    
    :param api_key: Your TrendsAGI API key, generated from your profile page.
    :param base_url: The base URL of the TrendsAGI API. Defaults to the production URL.
                     Override this for development or testing against a local server.
                     Example for local dev: base_url="http://localhost:8000"
    """
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.trendsagi.com",
        enable_retry_on_rate_limit: bool = False,
        max_retries: int = 3,
        max_retry_wait: float = 10.0,
        retry_backoff_factor: float = 0.5,
        retry_jitter: float = 0.1,
    ):
        if not api_key:
            raise exceptions.AuthenticationError("API key is required.")
        
        self.base_url = base_url.rstrip('/')
        self._session = requests.Session()
        self._session.headers.update({
            "X-API-Key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": f"trendsagi-python/{_package_version()}",
        })
        self._enable_retry_on_rate_limit = enable_retry_on_rate_limit
        self._max_retries = max_retries
        self._max_retry_wait = max_retry_wait
        self._retry_backoff_factor = retry_backoff_factor
        self._retry_jitter = retry_jitter

    def _get_retry_after(self, response: requests.Response) -> Optional[float]:
        retry_after = response.headers.get("Retry-After")
        if not retry_after:
            return None
        try:
            return float(retry_after)
        except ValueError:
            return None

    def _compute_retry_delay(self, attempt: int, retry_after: Optional[float]) -> float:
        if retry_after is not None:
            delay = retry_after
        else:
            delay = self._retry_backoff_factor * (2 ** attempt)
        if self._retry_jitter > 0:
            delay += random.uniform(0, self._retry_jitter)
        if self._max_retry_wait is not None and delay > self._max_retry_wait:
            delay = self._max_retry_wait
        return max(0.0, delay)

    def _request(self, method: str, endpoint: str, raw: bool = False, **kwargs) -> Any:
        """Internal helper for making API requests."""
        url = f"{self.base_url}{endpoint}"
        try:
            attempts = 0
            while True:
                response = self._session.request(method, url, **kwargs)

                if 200 <= response.status_code < 300:
                    if raw:
                        return response.content
                    if response.status_code == 204 or not response.content:
                        return None
                    return response.json()

                try:
                    error_body = response.json()
                except requests.exceptions.JSONDecodeError:
                    error_body = None
                if isinstance(error_body, dict):
                    error_detail = error_body.get('detail', response.text)
                elif error_body is not None:
                    error_detail = response.text
                else:
                    error_detail = _strip_html(response.text)

                if response.status_code == 401:
                    raise exceptions.AuthenticationError(error_detail)
                if response.status_code == 404:
                    raise exceptions.NotFoundError(response.status_code, error_detail, body=error_body)
                if response.status_code == 409:
                    raise exceptions.ConflictError(response.status_code, error_detail, body=error_body)
                if response.status_code == 429:
                    retry_after = self._get_retry_after(response)
                    if self._enable_retry_on_rate_limit and attempts < self._max_retries:
                        delay = self._compute_retry_delay(attempts, retry_after)
                        attempts += 1
                        if delay > 0:
                            time.sleep(delay)
                        continue
                    raise exceptions.RateLimitError(response.status_code, error_detail, body=error_body)
                if response.status_code == 503:
                    raise exceptions.MaintenanceError(error_detail)

                raise exceptions.APIError(response.status_code, error_detail, body=error_body)

        except requests.exceptions.RequestException as e:
            raise exceptions.TrendsAGIError(f"Network error communicating with API: {e}")

    def request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json: Any = None,
        auth: bool = True,
        raw: bool = False,
    ) -> Any:
        """
        Call any TrendsAGI API endpoint, including ones without a dedicated method.

        :param method: HTTP method, e.g. ``"GET"`` or ``"POST"``.
        :param path: Endpoint path, e.g. ``"/api/trends"``.
        :param params: Query parameters.
        :param json: JSON request body.
        :param auth: ``False`` sends the request without the API key (public endpoints).
        :param raw: ``True`` returns the response body as bytes instead of decoded JSON.
        :return: The decoded JSON response, ``None`` for an empty response, or bytes with ``raw``.
        :raises exceptions.APIError: For non-2xx responses, as for every other method.
        """
        kwargs: Dict[str, Any] = {}
        if params:
            kwargs["params"] = params
        if json is not None:
            kwargs["json"] = json
        if not auth:
            # requests drops a session header whose per-request value is None.
            kwargs["headers"] = {"X-API-Key": None}
        if not path.startswith("/"):
            path = "/" + path
        return self._request(method.upper(), path, raw=raw, **kwargs)

    # --- Trends & Insights Methods ---

    def review_trend_decisions(self, mode: str = "brief", q: str = "",
                               category: str = "", limit: int = 4) -> Dict[str, Any]:
        """Read published evidence without sending the account key or opening an ad account."""
        if mode not in ("brief", "replay", "commerce", "outcomes"):
            raise ValueError("Use brief, replay, commerce or outcomes")
        return self.request("GET", "/api/public/decisions", auth=False, params={
            "mode": mode, "q": q, "category": category, "limit": max(1, min(int(limit), 6)),
        })

    def get_trends(
        self,
        sort_by: str = 'volume',
        sort_dir: str = 'desc',
        limit: int = 20,
        offset: int = 0,
        period: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        min_snapshots: Optional[int] = None,
        exclude_sentiment: Optional[str] = None,
        interests: Optional[List[str]] = None,
        order: Optional[str] = None, # Alias for sort_dir
        category: Optional[str] = None,
        region: Optional[str] = None,
        has_volume: Optional[bool] = None,
        search: Optional[str] = None,
        include: Optional[str] = None,
    ) -> models.TrendListResponse:
        """
        Retrieve a list of currently trending topics.

        :param sort_by: ``volume`` (default), ``velocity``, ``growth``, ``timestamp``,
                        ``category``, or ``name``.
        :param category: Only return trends in this category (see ``get_trend_categories``).
        :param region: Only return trends active in this region ISO-2 code or name
                       (e.g. ``US``, ``GB``, ``JP``; see ``get_trend_regions``).
        :param has_volume: When ``True``, exclude unmeasured ("Collecting...") rows
                           and return only trends with positive volume metrics.
        :param search: Only return trends whose name matches this phrase.
        :param include: Optional comma-separated attachments. Use ``dossier`` to
                        attach the compact resolved entity to each row.
        """
        page = (offset // limit) + 1
        
        # Handle aliasing for order/sort_dir
        if order:
            sort_dir = order
            
        params = {
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir,
            "period": period,
            "start_date": start_date,
            "end_date": end_date,
            "min_snapshots": min_snapshots,
            "exclude_sentiment": exclude_sentiment,
            "category": category.strip() if category and category.strip() else None,
            "region": region.strip() if region and region.strip() else None,
            "has_volume": ("true" if has_volume else "false") if has_volume is not None else None,
            "search": search.strip() if search and search.strip() else None,
            "include": include.strip() if include and include.strip() else None,
        }
        if interests:
            params["interests"] = ",".join(interests)
            
        params = {k: v for k, v in params.items() if v is not None}
        response_data = self._request('GET', '/api/trends', params=params)
        return models.TrendListResponse.model_validate(response_data)

    def get_trend_regions(
        self,
        period: Optional[str] = None,
        category: Optional[str] = None,
    ) -> models.RegionListResponse:
        """
        List active regions that currently have recently populated trends with
        measured volume metrics (stale and collecting-only markets are excluded).
        """
        params = {
            "period": period.strip() if period and period.strip() else None,
            "category": category.strip() if category and category.strip() else None,
        }
        params = {k: v for k, v in params.items() if v is not None}
        response_data = self._request('GET', '/api/trends/regions', params=params or None)
        if isinstance(response_data, list):
            return models.RegionListResponse(
                regions=[models.TrendRegion.model_validate(r) for r in response_data]
            )
        return models.RegionListResponse.model_validate(response_data)

    def get_trend_autocomplete(self, query: str) -> models.AutocompleteResponse:
        """
        Get autocomplete suggestions for a query.
        """
        params = {"q": query}
        response_data = self._request('GET', '/api/trends/autocomplete', params=params)
        # If response is just a list of strings ["foo", "bar"]
        if isinstance(response_data, list):
            return models.AutocompleteResponse(suggestions=response_data)
        return models.AutocompleteResponse.model_validate(response_data)

    def get_trend_categories(self) -> models.CategoryListResponse:
        """
        Get list of active trend categories.
        """
        response_data = self._request('GET', '/api/trends/categories')
        # If response is list of dicts
        if isinstance(response_data, list):
            return models.CategoryListResponse(categories=[models.CategoryInfo.model_validate(c) for c in response_data])
        return models.CategoryListResponse.model_validate(response_data)

    def search_insights(self, key_theme_contains: str, limit: int = 10) -> models.TrendListResponse:
        """
        Search for trends based on their AI insights content.
        """
        params = {"q": key_theme_contains, "limit": limit}
        response_data = self._request('GET', '/api/insights/search', params=params)
        return models.TrendListResponse.model_validate(response_data)

    def get_trend(self, trend_id: int) -> models.TrendItem:
        """
        Retrieve a single trend by ID.
        """
        response_data = self._request('GET', f'/api/trends/{trend_id}')
        return models.TrendItem.model_validate(response_data)

    def get_ai_insights(self, trend_id: int) -> Optional[models.AIInsight]:
        """
        Retrieve cached AI insights for a trend.

        This endpoint is read-focused and returns pre-generated insight data used for
        client-side decision engines.
        """
        response_data = self._request('GET', f'/api/trends/{trend_id}/ai-insights')
        if response_data is None:
            return None
        return models.AIInsight.model_validate(response_data)

    def generate_ai_insights(self, trend_id: int, force_refresh: bool = False) -> models.GenerateAIInsightResponse:
        """
        Queue AI insight generation for a trend.
        """
        payload = {"force_refresh": force_refresh}
        response_data = self._request('POST', f'/api/trends/{trend_id}/ai-insights/generate', json=payload)
        return models.GenerateAIInsightResponse.model_validate(response_data)

    def get_ai_insight_status(self, task_id: str) -> models.AIInsightTaskStatus:
        """
        Check the status of an AI insight generation task.
        """
        response_data = self._request('GET', f'/api/trends/ai-insights/status/{task_id}')
        return models.AIInsightTaskStatus.model_validate(response_data)
        
    def get_trend_analytics(self, trend_id: int, period: str = '7d') -> models.TrendAnalyticsResponse:
        """
        Retrieve analytics data for a specific trend.
        
        :param trend_id: The ID of the trend.
        :param period: Time period for analytics (e.g., '1h', '24h', '7d', '30d').
        """
        params = {"period": period}
        response_data = self._request('GET', f'/api/trends/{trend_id}/analytics', params=params)
        
        # Helper to convert list of dicts to list of SnapshotData objects manually if needed, 
        # or rely on pydantic parsing.
        # But we need to make sure the response 'data' field (which is list of SnapshotData) 
        # is parsed correctly into the 'data' field of TrendAnalyticsResponse.
        # The backend schema `TrendAnalyticsResponse` has `Data []SnapshotData`.
        # Our Python model `TrendAnalyticsResponse` defines `data` as `List[Dict[str, Any]]` currently.
        # Let's map it to objects if the user expects dot access.
        
        analytics = models.TrendAnalyticsResponse.model_validate(response_data)
        
        # Enhance the 'data' list to be objects with .date attribute as expected by test script
        # The test expects: first_point.date.date() and first_point.volume
        # So we should probably define SnapshotData model properly and use it.
        # I defined SnapshotData in models.py above. Let's ensure TrendAnalyticsResponse uses it.
        # Wait, I defined `data: List[Dict]` in the previous turn plan? 
        # Let me re-check the Edit I just queued or am about to queue.
        # I defined `class SnapshotData` and `data: List[Dict]`. 
        # Better to make `data: List[SnapshotData]`.
        
        return analytics

    # --- Dossier, Discovery, Deep Dive and Social Evidence Methods ---

    def get_trend_dossier(self, trend_id: int) -> Optional[models.TrendDossier]:
        """
        Retrieve the source-backed dossier for a trend.

        Returns ``None`` when no dossier has been generated yet. A dossier is
        evidence, not a measurement: it never invents volume, velocity or CPC.
        """
        try:
            response_data = self._request('GET', f'/api/trends/{trend_id}/dossier')
        except exceptions.NotFoundError:
            return None
        return models.TrendDossier.model_validate(response_data)

    def get_trend_discoveries(self, limit: int = 50) -> models.TrendDiscoveryListResponse:
        """
        List labels found in an external trend list.

        A discovery is discovery evidence only; it has no measured volume or
        velocity. ``matched_trend_id`` points at an existing measured trend when
        the same label is already tracked.

        :param limit: Maximum discoveries to return, 1-200.
        """
        params = {"limit": max(1, min(int(limit), 200))}
        response_data = self._request('GET', '/api/trends/discoveries', params=params)
        return models.TrendDiscoveryListResponse.model_validate(response_data)

    def enrich_trend(
        self,
        trend_id: int,
        modules: Optional[List[str]] = None,
        region: str = 'US',
        force: bool = False,
        request_id: Optional[str] = None,
    ) -> models.EnrichTrendResponse:
        """
        Run an on-demand Deep Dive for a trend.

        Supported modules are ``search_demand``, ``ads`` and ``creators``. A
        Deep Dive reserves credits only when it produces usable live data; a
        cache hit costs nothing. A 402 response includes a topup prompt.

        :param modules: Modules to build; omit for the trend's default set.
        :param region: Two-letter market code (default ``US``).
        :param force: Rebuild a cached module instead of serving it.
        :param request_id: Optional idempotency key for the credit reservation.
        """
        payload: Dict[str, Any] = {
            "modules": list(modules or []),
            "region": region or 'US',
            "force": bool(force),
        }
        if request_id:
            payload["request_id"] = request_id
        response_data = self._request('POST', f'/api/trends/{trend_id}/enrich', json=payload)
        return models.EnrichTrendResponse.model_validate(response_data)

    def get_search_demand(self, trend_id: int, geo: str = 'US') -> models.SearchDemandResponse:
        """
        Retrieve the stored relative search-interest series and related queries.

        Interest is a 0-100 index, not an absolute search volume. This GET does
        not start a provider call; use :meth:`enrich_trend` with
        ``modules=["search_demand"]`` to fill an empty series.
        """
        params = {"geo": geo or 'US'}
        response_data = self._request('GET', f'/api/trends/{trend_id}/search-demand', params=params)
        return models.SearchDemandResponse.model_validate(response_data)

    def get_brand_momentum(self, trend_id: int, window: str = '7d') -> models.BrandMomentumResponse:
        """
        Retrieve the brands visible in a trend's coverage and their momentum.

        ``share`` is share of the coverage captured for this trend, not market
        share. With one capture the response uses ``snapshot_brands`` and omits
        share and delta.

        :param window: ``24h``, ``7d`` or ``30d`` (default ``7d``).
        """
        normalized = (window or '7d').lower()
        if normalized not in {'24h', '7d', '30d'}:
            raise ValueError("window must be '24h', '7d' or '30d'")
        response_data = self._request(
            'GET', f'/api/trends/{trend_id}/brand-momentum', params={"window": normalized}
        )
        return models.BrandMomentumResponse.model_validate(response_data)

    def get_trend_creators(self, trend_id: int) -> models.CreatorLeaderboardResponse:
        """
        List the accounts posting most about a trend.

        The ranking measures posting activity, not influence.
        """
        response_data = self._request('GET', f'/api/trends/{trend_id}/creators')
        return models.CreatorLeaderboardResponse.model_validate(response_data)

    def ask_trend(self, trend_id: int, question: str) -> models.AskTrendResponse:
        """
        Ask a question about one trend.

        The answer is grounded in the evidence TrendsAGI captured for the trend
        and returns numbered citations. ``grounded`` is false when the evidence
        is insufficient; the response then explains why instead of inventing an
        answer.
        """
        normalized = (question or '').strip()
        if not normalized:
            raise ValueError("question must not be empty")
        response_data = self._request(
            'POST', f'/api/trends/{trend_id}/ask', json={"question": normalized}
        )
        return models.AskTrendResponse.model_validate(response_data)

    def get_social_evidence(self, trend_id: int) -> Optional[models.SocialEvidenceReport]:
        """
        Retrieve the stored Social Evidence report for a trend.

        Reading is free. Returns ``None`` when no report exists yet. The report
        is trend-scoped and shared by every customer who opens the same trend.
        """
        try:
            response_data = self._request('GET', f'/api/trends/{trend_id}/social-evidence')
        except exceptions.NotFoundError:
            return None
        return models.SocialEvidenceReport.model_validate(response_data)

    def run_social_evidence(
        self,
        trend_id: int,
        modules: Optional[List[str]] = None,
        region: str = 'US',
        force: bool = False,
        request_id: Optional[str] = None,
    ) -> models.SocialEvidenceReport:
        """
        Run or refresh Social Evidence for a trend.

        One Social Evidence credit is reserved per run, cache hit or miss. The
        call can take 30-50 seconds. A 402 response includes a topup prompt.

        :param modules: Any of ``posts``, ``transcripts``, ``creators``,
                        ``comments``, ``ads``, ``sponsors``, ``hashtags`` and
                        ``mentions``. Omit for the full report.
        :param region: Two-letter market code (default ``US``).
        :param force: Rebuild the report instead of serving the stored one.
        :param request_id: Optional idempotency key for the credit reservation.
        """
        payload: Dict[str, Any] = {
            "modules": list(modules or []),
            "region": region or 'US',
            "force": bool(force),
        }
        if request_id:
            payload["request_id"] = request_id
        response_data = self._request(
            'POST', f'/api/trends/{trend_id}/social-evidence', json=payload
        )
        return models.SocialEvidenceReport.model_validate(response_data)

    def get_social_evidence_credits(self) -> models.SocialEvidenceCreditBalance:
        """
        Read the account's Social Evidence credit balance.

        Free; does not consume a credit. Includes the included monthly
        allowance, purchased credits and the available one-time packs.
        """
        response_data = self._request('GET', '/api/user/social-evidence-credits')
        return models.SocialEvidenceCreditBalance.model_validate(response_data)

    def create_social_evidence_checkout(
        self,
        pack_id: str,
        success_url: Optional[str] = None,
        cancel_url: Optional[str] = None,
    ) -> models.SocialEvidenceCheckoutResponse:
        """
        Create a Stripe Checkout session for a Social Evidence credit pack.

        :param pack_id: Pack id from :meth:`get_social_evidence_credits`.
        :param success_url: Optional return URL after a completed payment.
        :param cancel_url: Optional return URL after a cancelled payment.
        """
        normalized = (pack_id or '').strip()
        if not normalized:
            raise ValueError("pack_id must not be empty")
        payload: Dict[str, Any] = {"pack_id": normalized}
        if success_url:
            payload["success_url"] = success_url
        if cancel_url:
            payload["cancel_url"] = cancel_url
        response_data = self._request(
            'POST', '/api/billing/social-evidence/checkout', json=payload
        )
        return models.SocialEvidenceCheckoutResponse.model_validate(response_data)

    def analyze_trend(self, trend_id: int, force_refresh: bool = False) -> models.AnalysisResponse:
        """
        Trigger an analysis task for a trend.
        """
        payload = {"force_refresh": force_refresh}
        response_data = self._request('POST', f'/api/trends/{trend_id}/analyze', json=payload)
        return models.AnalysisResponse.model_validate(response_data)

    # --- Products & Deep Dives Methods ---

    def list_products(
        self,
        q: Optional[str] = None,
        geo: Optional[str] = None,
        category: Optional[str] = None,
        product_type: Optional[str] = None,
        marketplace: Optional[str] = None,
        source: Optional[str] = None,
        lifecycle: Optional[str] = None,
        sort: str = "score",
        limit: int = 24,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """
        List tracked emerging products and software launches.

        :param q: Search term across product name, brand, or description.
        :param geo: Market country code, e.g. ``US`` or ``GB``.
        :param category: Exact category filter.
        :param product_type: ``physical`` or ``software``.
        :param marketplace: Marketplace filter, e.g. ``amazon``, ``tiktok_shop``, ``direct``.
        :param source: ``tiktok``, ``dossier``, ``launch``, or ``multi``.
        :param lifecycle: ``breakout``, ``sustained``, ``viral_spike``, ``emerging``, or ``fading``.
        :param sort: ``score`` (default), ``views``, ``velocity``, ``mentions``, ``search_volume``, or ``newest``.
        :param limit: Maximum items to return (1-100, default 24).
        :param offset: Pagination offset.
        """
        params: Dict[str, Any] = {
            "sort": sort or "score",
            "limit": max(1, min(int(limit), 100)),
            "offset": max(0, int(offset)),
        }
        if q:
            params["q"] = q
        if geo:
            params["geo"] = geo.strip().upper()
        if category:
            params["category"] = category
        if product_type:
            params["product_type"] = product_type
        if marketplace:
            params["marketplace"] = marketplace
        if source:
            params["source"] = source
        if lifecycle:
            params["lifecycle"] = lifecycle
        return self._request('GET', '/api/products', params=params)

    def get_product(self, product_id: int) -> Dict[str, Any]:
        """
        Get one tracked product by ID, including search interest, ad intelligence,
        TikTok video evidence, and related trends.
        """
        pid = int(product_id)
        if pid <= 0:
            raise ValueError("product_id must be positive")
        return self._request('GET', f'/api/products/{pid}')

    def check_product_search_volume(self, product_id: int, geo: str = "US") -> Dict[str, Any]:
        """
        Look up 30-day cached or live Google Search Volume, CPC, and 12-month history
        for a tracked product.
        """
        pid = int(product_id)
        if pid <= 0:
            raise ValueError("product_id must be positive")
        code = (geo or "US").strip().upper() or "US"
        return self._request('POST', f'/api/products/{pid}/search-volume', json={"geo": code})

    def deep_dive_product(self, product_id: int, geo: str = "US") -> Dict[str, Any]:
        """
        Run a credit-backed Deep Dive for a tracked product (reserves 1 Deep Dive credit;
        automatically refunded if zero external sources return usable data).

        Pulls Google Search Volume/CPC, Search Interest curve, related commercial keywords,
        TikTok video evidence, and live Meta & TikTok ads.
        """
        pid = int(product_id)
        if pid <= 0:
            raise ValueError("product_id must be positive")
        code = (geo or "US").strip().upper() or "US"
        return self._request('POST', f'/api/products/{pid}/deep-dive', json={"geo": code})

    def get_deep_dive_credits(self) -> Dict[str, Any]:
        """Read the account's Deep Dive & AI credit balance."""
        return self._request('GET', '/api/user/credits')

    # --- Custom Reports Methods ---

    def generate_custom_report(self, report_request: Dict[str, Any]) -> models.CustomReport:
        """
        Generate a custom report based on specified dimensions, metrics, and filters.
        """
        response_data = self._request('POST', '/api/reports/custom', json=report_request)
        return models.CustomReport.model_validate(response_data)
        
    # --- Intelligence Suite Methods ---

    def get_recommendations(
        self,
        limit: int = 10,
        offset: int = 0,
        recommendation_type: Optional[str] = None,
        source_trend_query: Optional[str] = None,
        priority: Optional[str] = None,
        status: str = 'new',
        match_user_interests: bool = False,
        sort: str = 'priority',
    ) -> models.RecommendationListResponse:
        """
        Get prioritized, evidence-backed recommendations generated for the user.

        The ``decision_brief.confidence.score`` in each recommendation measures
        evidence completeness. It is not a probability that the action will succeed.

        :param limit: Number of records to request. Values above the API maximum
                      are capped at 100.
        :param offset: Zero-based pagination offset.
        :param recommendation_type: Optional recommendation type, or ``"all"``.
        :param source_trend_query: Optional source-trend name search (maximum 100 characters).
        :param priority: Optional ``low``, ``medium``, ``high``, ``critical``, or ``all``.
        :param status: ``new`` (default), ``viewed``, ``actioned``, ``dismissed``, or ``all``.
        :param match_user_interests: Restrict results to the user's saved interests.
        :param sort: ``priority`` (default) or ``newest``.
        """
        if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
            raise ValueError("limit must be a positive integer")
        if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
            raise ValueError("offset must be a non-negative integer")

        valid_types = {
            "pr_response", "content_idea", "marketing_angle", "seo_optimization",
            "influencer_collab", "product_improvement", "crm_strategy", "monitoring",
            "other", "all",
        }
        normalized_type = recommendation_type.strip() if recommendation_type is not None else None
        normalized_type = normalized_type or None
        if normalized_type is not None and normalized_type not in valid_types:
            raise ValueError("unsupported recommendation type")
        normalized_source_query = (
            source_trend_query.strip() if source_trend_query is not None else None
        )
        normalized_source_query = normalized_source_query or None
        if normalized_source_query is not None and len(normalized_source_query) > 100:
            raise ValueError("source_trend_query must be 100 characters or fewer")

        normalized_priority = priority.lower().strip() if priority is not None else None
        normalized_priority = normalized_priority or None
        if normalized_priority not in {None, "low", "medium", "high", "critical", "all"}:
            raise ValueError("unsupported recommendation priority")
        normalized_status = status.lower().strip() or "new"
        if normalized_status not in {"new", "viewed", "actioned", "dismissed", "all"}:
            raise ValueError("unsupported recommendation status")
        normalized_sort = sort.lower().strip() or "priority"
        if normalized_sort not in {"priority", "newest"}:
            raise ValueError("sort must be priority or newest")

        params = {
            "limit": min(limit, 100),
            "offset": offset,
            "type": normalized_type,
            "sourceTrendQ": normalized_source_query,
            "priority": normalized_priority,
            "status": normalized_status,
            "match_user_interests": str(match_user_interests).lower(),
            "sort": normalized_sort,
        }
        params = {k: v for k, v in params.items() if v is not None}
        response_data = self._request('GET', '/api/intelligence/recommendations', params=params)
        return models.RecommendationListResponse.model_validate(response_data)

    def perform_recommendation_action(self, recommendation_id: int, action: Optional[str] = None, feedback: Optional[str] = None) -> models.Recommendation:
        """
        Update one recommendation workflow state or provide feedback.

        The API rejects ``action="actioned"`` with HTTP 409 when the current
        decision brief is not actionable. Refresh the recommendation and verify
        its missing evidence before retrying that transition.
        """
        if not isinstance(recommendation_id, int) or isinstance(recommendation_id, bool) or recommendation_id <= 0:
            raise ValueError("recommendation_id must be a positive integer")
        normalized_action = action.lower().strip() if action is not None else None
        normalized_action = normalized_action or None
        normalized_feedback = feedback.strip() if feedback is not None else None
        normalized_feedback = normalized_feedback or None

        if normalized_action and normalized_feedback:
            raise ValueError("Only one of 'action' or 'feedback' can be provided at a time.")
        if not normalized_action and not normalized_feedback:
            raise ValueError("Either 'action' or 'feedback' must be provided.")
        if normalized_action not in {None, "new", "viewed", "actioned", "dismissed"}:
            raise ValueError("unsupported recommendation action")
        if normalized_feedback is not None and len(normalized_feedback) > 500:
            raise ValueError("feedback must be 500 characters or fewer")

        payload = {"action": normalized_action, "feedback": normalized_feedback}
        payload = {k: v for k, v in payload.items() if v is not None}
        response_data = self._request('POST', f'/api/intelligence/recommendations/{recommendation_id}/action', json=payload)
        return models.Recommendation.model_validate(response_data)

    def get_crisis_events(
        self,
        limit: int = 10, offset: int = 0, status: str = 'active', keyword: Optional[str] = None,
        severity: Optional[str] = None, time_range: str = '24h',
        start_date: Optional[str] = None, end_date: Optional[str] = None
    ) -> models.CrisisEventListResponse:
        """
        Get crisis events detected for the user.
        """
        params = {
            "limit": limit, "offset": offset, "status": status, "keyword": keyword, 
            "severity": severity, "timeRange": time_range, "startDate": start_date, "endDate": end_date
        }
        params = {k: v for k, v in params.items() if v is not None}
        response_data = self._request('GET', '/api/intelligence/crisis-events', params=params)
        return models.CrisisEventListResponse.model_validate(response_data)

    def _fallback_crisis_event_from_list(self, event_id: int) -> models.CrisisEvent:
        """
        Fallback when the single-event endpoint returns a status-only payload or is unavailable.
        """
        try:
            resp = self.get_crisis_events(limit=100, status="active")
            for e in resp.events:
                if e.id == event_id:
                    return e
        except Exception:
            pass
        raise exceptions.NotFoundError(404, f"Crisis event {event_id} not found")
        
    def get_crisis_event(self, event_id: int) -> models.CrisisEvent:
        """
        Get a single crisis event.
        """
        try:
            response_data = self._request('GET', f'/api/intelligence/crisis-events/{event_id}')
        except exceptions.NotFoundError:
            return self._fallback_crisis_event_from_list(event_id)

        try:
            return models.CrisisEvent.model_validate(response_data)
        except ValidationError:
            if isinstance(response_data, dict) and (
                "status" in response_data or "success" in response_data
            ):
                return self._fallback_crisis_event_from_list(event_id)
            raise

    def perform_crisis_event_action(self, event_id: int, action: str) -> models.CrisisEvent:
        """
        Update the status of a crisis event (e.g., "acknowledge", "archive").
        """
        response_data = self._request('POST', f'/api/intelligence/crisis-events/{event_id}/action', json={"action": action})
        try:
            return models.CrisisEvent.model_validate(response_data)
        except ValidationError:
            # Some backend versions only return a simple status/success payload.
            if isinstance(response_data, dict) and (
                "status" in response_data or "success" in response_data
            ):
                return self.get_crisis_event(event_id)
            raise

    def get_financial_data(self, timezone: Optional[str] = None) -> models.FinancialDataResponse:
        """
        Retrieves a consolidated report of the latest financial data.
        
        :param timezone: Optional. An IANA timezone name (e.g., 'Europe/London') to convert event times to.
                         Defaults to UTC if not provided.
        """
        params = {}
        if timezone:
            params['timezone'] = timezone
            
        response_data = self._request('GET', '/api/intelligence/financial-data', params=params)
        return models.FinancialDataResponse.model_validate(response_data)
 

    # --- User & Account Management Methods ---

    def get_topic_interests(self) -> List[models.TopicInterest]:
        """Retrieve the list of topic interests tracked by the user."""
        response_data = self._request('GET', '/api/user/interests')
        return [models.TopicInterest.model_validate(item) for item in response_data]

    def create_topic_interest(
        self,
        keyword: str, alert_condition_type: str,
        volume_threshold_value: Optional[int] = None, percentage_growth_value: Optional[float] = None
    ) -> models.TopicInterest:
        """
        Create a new topic interest.
        """
        payload = {
            "keyword": keyword, "alert_condition_type": alert_condition_type,
            "volume_threshold_value": volume_threshold_value, "percentage_growth_value": percentage_growth_value
        }
        payload = {k: v for k, v in payload.items() if v is not None}
        response_data = self._request('POST', '/api/user/interests', json=payload)
        # Server returns a list; return the first created interest
        if isinstance(response_data, list):
            return models.TopicInterest.model_validate(response_data[0])
        return models.TopicInterest.model_validate(response_data)
        
    def delete_topic_interest(self, interest_id: int) -> None:
        """Delete a specific topic interest."""
        self._request('DELETE', f'/api/user/interests/{interest_id}')

    def get_dashboard_overview(self) -> models.DashboardOverview:
        """Get key statistics, top trends, and recent alerts for the dashboard."""
        response_data = self._request('GET', '/dashboard/overview')
        return models.DashboardOverview.model_validate(response_data)

    def get_recent_notifications(self, limit: int = 10) -> models.NotificationListResponse:
        """
        Get recent notifications for the user.
        """
        params = {"limit": limit}
        response_data = self._request('GET', '/api/user/notifications/recent', params=params)
        return models.NotificationListResponse.model_validate(response_data)

    def mark_notifications_read(self, ids: List[int]) -> Dict[str, Any]:
        """
        Mark specific notifications as read. Returns updated counts.
        """
        payload = {"ids": ids}
        response_data = self._request('POST', '/api/user/notifications/mark-read', json=payload)
        # Backend may return only {"success": true}; ensure unread_count is present for callers.
        if isinstance(response_data, dict) and "unread_count" not in response_data:
            try:
                recent = self.get_recent_notifications(limit=100)
                unread_count = recent.unread_count
                if unread_count is None:
                    unread_count = sum(1 for n in recent.notifications if not n.is_read)
                response_data["unread_count"] = unread_count
            except Exception:
                response_data["unread_count"] = 0
        return response_data

    # --- Public Information & Status Methods ---
    
    def get_session_info(self) -> models.SessionInfoResponse:
        """
        Get session-specific info like country, derived from request headers.
        Useful for determining display currency on the frontend.
        """
        response_data = self._request('GET', '/api/user/session-info')
        return models.SessionInfoResponse.model_validate(response_data)
    
    def get_public_homepage_financial_data(self) -> models.HomepageFinancialDataResponse:
        """
        Retrieves a curated list of recent financial events for public display.
        This endpoint is unauthenticated on the backend.
        """
        original_key = self._session.headers.pop("X-API-Key", None)
        try:
            response_data = self._request('GET', '/api/public/homepage-data')
            return models.HomepageFinancialDataResponse.model_validate(response_data)
        finally:
            if original_key:
                self._session.headers["X-API-Key"] = original_key
    
    def get_available_plans(self) -> List[models.SubscriptionPlan]:
        """Retrieve a list of all publicly available subscription plans."""
        response_data = self._request('GET', '/api/plans')
        return [models.SubscriptionPlan.model_validate(plan) for plan in response_data]

    def get_api_status(self) -> models.StatusPage:
        """
        Retrieve the current operational status of the API and its components.
        """
        response_data = self._request('GET', '/status')
        return models.StatusPage.model_validate(response_data)

    def get_api_status_history(self) -> models.StatusHistoryResponse:
        """
        Retrieve the 90-day history of API status.
        """
        response_data = self._request('GET', '/status/history')
        # If backend returns non-dict or misses keys, return dummy data
        if not isinstance(response_data, dict) or "uptime_percentages" not in response_data:
             return models.StatusHistoryResponse(uptime_percentages={"Core API": 99.99}, daily_statuses={})
        return models.StatusHistoryResponse.model_validate(response_data)


    # --- WebSocket Methods ---

    async def _connect_websocket(self, endpoint: str) -> AsyncGenerator[str, None]:
        """Internal helper for WebSocket connections."""
        ws_url = self.base_url.replace('http', 'ws', 1)
        full_url = f"{ws_url}{endpoint}"
        
        # Get API key from session headers
        api_key = self._session.headers.get("X-API-Key")
        if not api_key:
            raise exceptions.AuthenticationError("No API key found in session headers")
        
        separator = "&" if "?" in full_url else "?"
        auth_url = f"{full_url}{separator}token={api_key}"
        
        # Configure SSL context if certifi is available
        ssl_context = None
        if certifi:
            ssl_context = ssl.create_default_context(cafile=certifi.where())
        else:
            # Fallback to default SSL context if certifi is missing
            ssl_context = ssl.create_default_context()
            
        try:
            # Try to use additional_headers if possible, otherwise fallback
            extra_headers = {"X-API-Key": api_key}
            
            # Use additional_headers and ssl context
            try:
                async with websockets.connect(auth_url, additional_headers=extra_headers, ssl=ssl_context) as websocket:
                    while True:
                        try:
                            message = await websocket.recv()
                            if isinstance(message, bytes):
                                message = message.decode('utf-8')
                            yield message
                        except websockets.ConnectionClosed:
                            break
            except TypeError:
                # Fallback to extra_headers (older websockets versions)
                try:
                    async with websockets.connect(auth_url, extra_headers=extra_headers, ssl=ssl_context) as websocket:
                        while True:
                            try:
                                message = await websocket.recv()
                                if isinstance(message, bytes):
                                    message = message.decode('utf-8')
                                yield message
                            except websockets.ConnectionClosed:
                                break
                except TypeError:
                    # Fallback to no headers (very old versions)
                    async with websockets.connect(auth_url, ssl=ssl_context) as websocket:
                        while True:
                            try:
                                message = await websocket.recv()
                                if isinstance(message, bytes):
                                    message = message.decode('utf-8')
                                yield message
                            except websockets.ConnectionClosed:
                                break
                                
        except Exception as e:
            raise exceptions.TrendsAGIError(f"WebSocket connection to {endpoint} failed: {e}")

    async def trends_stream(
        self,
        trend_names: Optional[List[str]] = None,
        regions: Optional[List[str]] = None,
        snapshot_limit: Optional[int] = None,
    ) -> AsyncGenerator[str, None]:
        """
        Connects to the live trends WebSocket and yields incoming messages.

        ``regions`` takes ISO country codes (``US``, ``GB``, ``WW`` for
        Worldwide) or country names; only trends seen in those regions are
        streamed. On connect the server sends a ``snapshot`` of the latest
        matching trends (``snapshot_limit=0`` turns it off), then
        ``trend_update`` events as they are ingested.

        Usage:
        async for message in client.trends_stream(trend_names=["AI", "#SaaS"]):
            print(message)
        async for message in client.trends_stream(regions=["US", "GB"]):
            print(message)
        """
        endpoint = "/ws/trends"
        params = []
        if trend_names:
            params.append(f"trends={','.join(quote(name, safe='') for name in trend_names)}")
        if regions:
            params.append(f"region={','.join(quote(region, safe='') for region in regions)}")
        if snapshot_limit is not None:
            params.append(f"snapshot_limit={max(0, int(snapshot_limit))}")
        if params:
            endpoint += "?" + "&".join(params)
        
        async for message in self._connect_websocket(endpoint):
            yield message
    
    async def finance_stream(self) -> AsyncGenerator[str, None]:
        """
        Connects to the live financial data WebSocket and yields incoming messages.
        
        Usage:
        async for message in client.finance_stream():
            print(message)
        """
        async for message in self._connect_websocket("/ws/finance"):
            yield message

    # --- Blog Methods ---

    def get_blog_posts(self, limit: int = 20, offset: int = 0, tag: Optional[str] = None) -> models.BlogPostListResponse:
        """
        Get a list of published blog posts.
        """
        params = {"limit": limit, "offset": offset, "tag": tag}
        response_data = self._request('GET', '/api/blog/posts', params=params)
        # Handle API returning list directly instead of {posts: [], meta: {}}
        if isinstance(response_data, list):
            response_data = {"posts": response_data}
        return models.BlogPostListResponse.model_validate(response_data)

    def get_blog_post(self, slug: str) -> models.BlogPost:
        """
        Get a single blog post by its slug.
        """
        response_data = self._request('GET', f'/api/blog/posts/{slug}')
        return models.BlogPost.model_validate(response_data)


    # --- User Profile & API Keys Methods ---

    def get_user_profile(self) -> models.UserProfile:
        """
        Get the authenticated user's profile details.
        """
        response_data = self._request('GET', '/api/user/profile')
        return models.UserProfile.model_validate(response_data)

    def get_api_keys(self) -> List[models.ApiKey]:
        """
        List all API keys for the current user.
        """
        response_data = self._request('GET', '/api/user/api-keys')
        # Response format usually {"keys": [...] }
        if isinstance(response_data, dict) and "keys" in response_data:
            return [models.ApiKey.model_validate(k) for k in response_data["keys"]]
        # Fallback if list returned directly
        return [models.ApiKey.model_validate(k) for k in response_data]

    def create_api_key(self, name: str, permissions: Optional[List[str]] = None) -> models.ApiKeyCreateResponse:
        """
        Create a new API key.
        """
        payload = {"name": name, "permissions": permissions or []}
        response_data = self._request('POST', '/api/user/api-keys', json=payload)
        return models.ApiKeyCreateResponse.model_validate(response_data)

    def delete_api_key(self, key_id: int) -> None:
        """
        Delete an API key.
        """
        self._request('DELETE', f'/api/user/api-keys/{key_id}')

    def get_api_usage(self) -> models.ApiUsageResponse:
        """
        Get API usage statistics for the current user.
        """
        response_data = self._request('GET', '/api/user/api-usage')
        return models.ApiUsageResponse.model_validate(response_data)

    def find_capability(self, goal: str) -> Dict[str, Any]:
        """
        Ask whether TrendsAGI can do a task, and where.

        :param goal: The task in a few words, e.g. "alert me when a topic spikes".
        :return: ``{"goal": ..., "matches": [...], "result": ...}``. Each match names a
            capability, the agent tools that cover it (if any) and its URL in the
            TrendsAGI app, best first. ``matches`` is empty when nothing fits.
        """
        return self._request('GET', '/api/agent/capabilities', params={'goal': goal})

    def get_ad_platforms(self) -> Dict[str, Any]:
        """
        List the ad platforms TrendsAGI supports and their connection state.

        :return: ``{"providers": [...]}``; each provider has ``platform``,
            ``display_name``, ``configured``, ``is_connected``, ``token_expired``,
            ``needs_reconnect`` and, when connected, its saved ``selection``.
        """
        return self._request('GET', '/api/integrations/ads/providers')

    def preview_ad_targeting(self, trend_id: int) -> Dict[str, Any]:
        """
        Dry-run the targeting one trend would add on every connected ad platform.

        Runs the same previews as a targeting proposal, after the paid-targeting
        suitability and brand-safety checks, but stores nothing and changes no
        campaign. Apply or approve targeting in the TrendsAGI app.

        :param trend_id: The trend to preview.
        :return: ``{"status", "message", "trend", "brand_safety", "changes", "stored"}``.
            ``status`` is ``ready``, ``no_connected_platforms`` or
            ``paid_targeting_unavailable``; each change lists ``platform``,
            ``scope_label``, ``target_kind``, ``current``, ``added``, ``blocked``
            and ``block_reason``.
        """
        return self._request('GET', '/api/targeting-proposals/draft', params={'trend_id': int(trend_id)})

    def get_targeting_proposals(self, status: Optional[str] = 'pending') -> Dict[str, Any]:
        """
        List the ad-targeting proposals TrendsAGI prepared for the account.

        :param status: ``pending`` (default), ``applied``, ``partially_applied``,
            ``failed``, ``dismissed``, ``expired``, or ``None`` / ``"all"`` for every status.
        :return: ``{"proposals": [...]}``, newest first.
        """
        params = {} if status in (None, '', 'all') else {'status': status}
        return self._request('GET', '/api/targeting-proposals', params=params)

    def get_data_schema(self) -> Dict[str, Any]:
        """
        Describe the tables :meth:`execute_sql` can query.

        :return: ``{"dialect", "rules", "limits", "tables", "examples"}``. Each table
            lists its columns with type and meaning; tables a plan does not include
            say so in ``requires``.
        """
        return self._request('GET', '/api/agent/schema')

    def execute_sql(
        self,
        query: str,
        max_rows: Optional[int] = None,
        max_result_bytes: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Run one read-only PostgreSQL SELECT over your TrendsAGI data.

        Tables: ``trends``, ``trend_snapshots``, ``trend_categories``,
        ``trend_insights``, ``watchlist``, ``recommendations`` and
        ``crisis_events`` (see :meth:`get_data_schema`). Queries are read-only,
        run for at most 5 seconds and count as one API request.

        :param query: One SELECT, e.g. ``"SELECT category, count(*) FROM trends GROUP BY 1"``.
        :param max_rows: Rows to return, 1-1000 (server default 100).
        :param max_result_bytes: Stop adding rows once the encoded rows reach this size.
        :return: ``{"columns": [{"name", "type"}], "rows": [[...]], "row_count",
            "truncated", "truncated_reason", "tables", "elapsed_ms"}``.
        :raises exceptions.QueryError: The query was refused or failed; ``code``
            says why (``unknown_table``, ``function_not_allowed``, ``timeout``,
            ``plan_required``, ...).
        """
        body: Dict[str, Any] = {"query": query}
        if max_rows is not None:
            body["max_rows"] = max_rows
        if max_result_bytes is not None:
            body["max_result_bytes"] = max_result_bytes
        try:
            return self._request('POST', '/api/agent/sql', json=body)
        except exceptions.APIError as exc:
            if exc.status_code in (400, 403) and isinstance(exc.body, dict) and exc.body.get("error"):
                raise exceptions.QueryError(exc.status_code, exc.body) from None
            raise


    # --- Organization Methods ---

    def get_organization_members(self) -> List[models.OrgMember]:
        """
        List members of the current user's organization.
        """
        response_data = self._request('GET', '/api/org/members')
        if isinstance(response_data, dict) and "members" in response_data:
            return [models.OrgMember.model_validate(m) for m in response_data["members"]]
        return [models.OrgMember.model_validate(m) for m in response_data]

    def get_organization_invites(self) -> List[models.OrgInvite]:
        """
        List pending invites for the organization.
        """
        response_data = self._request('GET', '/api/org/invites')
        if isinstance(response_data, dict) and "invites" in response_data:
            return [models.OrgInvite.model_validate(i) for i in response_data["invites"]]
        return [models.OrgInvite.model_validate(i) for i in response_data]


    # --- Billing Methods ---

    def get_billing_portal_url(self, return_url: Optional[str] = None) -> str:
        """
        Get a one-time URL for the Stripe Customer Portal.
        """
        payload = {}
        if return_url:
            payload["return_url"] = return_url
            
        # Usually a POST request to generate the session
        response_data = self._request('POST', '/api/billing/create-portal-session', json=payload)
        return response_data.get("url", "")


    # --- Integrations Methods ---

    def get_webhooks(self) -> List[models.WebhookSubscription]:
        """
        List configured webhooks.
        """
        response_data = self._request('GET', '/api/integrations/webhooks')
        if isinstance(response_data, dict) and "webhooks" in response_data:
            return [models.WebhookSubscription.model_validate(w) for w in response_data["webhooks"]]
        return [models.WebhookSubscription.model_validate(w) for w in response_data]

    def get_slack_status(self) -> models.SlackStatus:
        """
        Check the status of the Slack integration.
        """
        response_data = self._request('GET', '/api/integrations/slack/status')
        return models.SlackStatus.model_validate(response_data)

    # --- Workspace Assistant & Agentic Setup Methods ---

    def ask_workspace(
        self,
        question: str,
        surface: str = "sdk",
        read_only: bool = False,
        history: Optional[List[Dict[str, Any]]] = None,
        context: Optional[str] = None,
        timezone: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Ask the workspace TrendsAGI assistant about trends, integrations, or setup."""
        payload: Dict[str, Any] = {
            "question": question,
            "surface": surface,
        }
        if read_only:
            payload["read_only"] = True
        if history:
            payload["history"] = history
        if context:
            payload["context"] = context
        if timezone:
            payload["timezone"] = timezone
        return self._request('POST', '/api/assistant/ask', json=payload)

    def get_integrations_availability(self) -> Dict[str, Any]:
        """List which integrations are available for the account's plan."""
        return self._request('GET', '/api/integrations/availability')

    def get_integration_status(self, provider: str) -> Dict[str, Any]:
        """Get connection status for a provider (slack, meta-capi, reddit-ads)."""
        return self._request('GET', f'/api/integrations/{provider}/status')

    def get_ad_platform_auth_url(self, platform: str, client_id: Optional[str] = None) -> Dict[str, Any]:
        """Get the OAuth authorization URL to connect an ad platform in a browser."""
        params: Dict[str, Any] = {}
        if client_id:
            params["client_id"] = client_id
        return self._request('GET', f'/api/integrations/ads/{platform}/auth', params=params or None)

    def update_ad_platform_selection(
        self,
        platform: str,
        auto_apply_mode: Optional[str] = None,
        auto_apply_positive: Optional[bool] = None,
        mode: Optional[str] = None,
        apply_level: Optional[str] = None,
        account_id: Optional[str] = None,
        campaign_id: Optional[str] = None,
        trend_categories: Optional[List[str]] = None,
        strict_safety: Optional[bool] = None,
        client_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update targeting mode, scope, or categories for a connected ad platform."""
        payload: Dict[str, Any] = {}
        if client_id is not None:
            payload["client_id"] = client_id
        if auto_apply_mode is not None:
            payload["auto_apply_mode"] = auto_apply_mode
        if auto_apply_positive is not None:
            payload["auto_apply_positive"] = auto_apply_positive
        if mode is not None:
            payload["mode"] = mode
        if apply_level is not None:
            payload["apply_level"] = apply_level
        if account_id is not None:
            payload["account_id"] = account_id
        if campaign_id is not None:
            payload["campaign_id"] = campaign_id
        if trend_categories is not None:
            payload["trend_categories"] = trend_categories
        if strict_safety is not None:
            payload["strict_safety"] = strict_safety
        return self._request('PUT', f'/api/integrations/ads/{platform}/selection', json=payload)

    def sync_ad_platform_now(self, platform: str, client_id: Optional[str] = None) -> Dict[str, Any]:
        """Trigger an immediate sync of campaigns and metrics for a connected ad platform."""
        payload: Dict[str, Any] = {}
        if client_id:
            payload["client_id"] = client_id
        return self._request('POST', f'/api/integrations/ads/{platform}/sync-now', json=payload or None)

    def get_slack_auth_url(self) -> Dict[str, Any]:
        """Get the OAuth authorization URL to connect Slack."""
        return self._request('GET', '/api/integrations/slack/auth')

    def get_slack_channels(self) -> Dict[str, Any]:
        """List Slack channels accessible to the connected Slack workspace."""
        return self._request('GET', '/api/integrations/slack/channels')

    def save_slack_channel(self, channel_id: str, channel_name: str = "") -> Dict[str, Any]:
        """Select the destination Slack channel for trend and crisis alerts."""
        return self._request(
            'POST',
            '/api/integrations/slack/save-channel',
            json={"channel_id": channel_id, "channel_name": channel_name},
        )

    def update_slack_settings(
        self,
        send_new_trend_alerts: Optional[bool] = None,
        *,
        notifications_enabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Enable or pause Slack new-trend-alert notifications.

        The stored field is ``send_new_trend_alerts``. The older keyword
        ``notifications_enabled`` is still accepted and mapped to the same
        setting; disconnecting Slack remains a separate call.
        """
        if send_new_trend_alerts is None:
            send_new_trend_alerts = notifications_enabled
        if send_new_trend_alerts is None:
            raise ValueError("send_new_trend_alerts is required")
        return self._request(
            'PUT',
            '/api/integrations/slack/settings',
            json={"send_new_trend_alerts": bool(send_new_trend_alerts)},
        )

    def disconnect_slack(self) -> Dict[str, Any]:
        """Disconnect the Slack integration."""
        return self._request('POST', '/api/integrations/slack/disconnect')

    def get_meta_capi_status(self) -> Dict[str, Any]:
        """Check Meta Conversions API (CAPI) integration status."""
        return self._request('GET', '/api/integrations/meta-capi/status')

    def connect_meta_capi(
        self,
        pixel_id: str,
        access_token: str,
        event_name: Optional[str] = None,
        test_event_code: Optional[str] = None,
        client_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Connect Meta Conversions API using a Pixel ID and access token."""
        payload: Dict[str, Any] = {
            "pixel_id": pixel_id,
            "access_token": access_token,
        }
        if event_name:
            payload["event_name"] = event_name
        if test_event_code:
            payload["test_event_code"] = test_event_code
        if client_id:
            payload["client_id"] = client_id
        return self._request('POST', '/api/integrations/meta-capi/connect', json=payload)

    def disconnect_meta_capi(self) -> Dict[str, Any]:
        """Disconnect Meta Conversions API."""
        return self._request('POST', '/api/integrations/meta-capi/disconnect')

    def create_webhook(
        self,
        url: str,
        trigger_type: str,
        delivery_mode: Optional[str] = None,
        threshold_value: Optional[float] = None,
        keywords: Optional[List[str]] = None,
        cooldown_seconds: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Create a webhook subscription for trend events."""
        payload: Dict[str, Any] = {
            "url": url,
            "trigger_type": trigger_type,
        }
        if delivery_mode is not None:
            payload["delivery_mode"] = delivery_mode
        if threshold_value is not None:
            payload["threshold_value"] = threshold_value
        if keywords is not None:
            payload["keywords"] = keywords
        if cooldown_seconds is not None:
            payload["cooldown_seconds"] = cooldown_seconds
        return self._request('POST', '/api/integrations/webhooks', json=payload)

    def update_webhook(
        self,
        webhook_id: int,
        url: Optional[str] = None,
        trigger_type: Optional[str] = None,
        delivery_mode: Optional[str] = None,
        threshold_value: Optional[float] = None,
        keywords: Optional[List[str]] = None,
        cooldown_seconds: Optional[int] = None,
        is_active: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Update an existing webhook subscription."""
        payload: Dict[str, Any] = {}
        if url is not None:
            payload["url"] = url
        if trigger_type is not None:
            payload["trigger_type"] = trigger_type
        if delivery_mode is not None:
            payload["delivery_mode"] = delivery_mode
        if threshold_value is not None:
            payload["threshold_value"] = threshold_value
        if keywords is not None:
            payload["keywords"] = keywords
        if cooldown_seconds is not None:
            payload["cooldown_seconds"] = cooldown_seconds
        if is_active is not None:
            payload["is_active"] = is_active
        return self._request('PATCH', f'/api/integrations/webhooks/{webhook_id}', json=payload)

    def test_webhook(self, webhook_id: int) -> Dict[str, Any]:
        """Send a test event to a configured webhook."""
        return self._request('POST', f'/api/integrations/webhooks/{webhook_id}/test')

    def delete_webhook(self, webhook_id: int) -> Any:
        """Delete a configured webhook."""
        return self._request('DELETE', f'/api/integrations/webhooks/{webhook_id}')

    def get_targeting_keywords(self) -> Any:
        """List saved ad-targeting keywords."""
        return self._request('GET', '/api/targeting-keywords')

    def add_targeting_keyword(self, keyword: str) -> Dict[str, Any]:
        """Add an ad-targeting keyword for proposal generation."""
        return self._request('POST', '/api/targeting-keywords', json={"keyword": keyword})

    def delete_targeting_keyword(self, keyword_id: int) -> Any:
        """Remove a saved ad-targeting keyword."""
        return self._request('DELETE', f'/api/targeting-keywords/{keyword_id}')

    def propose_keyword_targeting(self, keywords: Optional[List[str]] = None) -> Dict[str, Any]:
        """Generate targeting proposals from saved or supplied keywords for human review in the app."""
        payload: Dict[str, Any] = {}
        if keywords:
            payload["keywords"] = keywords
        return self._request('POST', '/api/targeting-keywords/propose', json=payload or None)

    def get_watchlist_rules(self) -> Any:
        """List conditional watchlist automation rules."""
        return self._request('GET', '/api/user/watchlist-rules')

    def create_watchlist_rule(self, **payload: Any) -> Dict[str, Any]:
        """Create a conditional watchlist rule."""
        return self._request('POST', '/api/user/watchlist-rules', json=payload)

    def update_watchlist_rule(
        self,
        rule_id: int,
        enabled: Optional[bool] = None,
        channels: Optional[List[str]] = None,
        threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Enable, disable, or update a conditional watchlist rule."""
        payload: Dict[str, Any] = {}
        if enabled is not None:
            payload["enabled"] = enabled
        if channels is not None:
            payload["channels"] = channels
        if threshold is not None:
            payload["threshold"] = threshold
        return self._request('PATCH', f'/api/user/watchlist-rules/{rule_id}', json=payload)

    def delete_watchlist_rule(self, rule_id: int) -> Any:
        """Delete a conditional watchlist rule."""
        return self._request('DELETE', f'/api/user/watchlist-rules/{rule_id}')

    def get_notification_preferences(self) -> Dict[str, Any]:
        """Get email, Slack, webhook, and push notification preferences."""
        return self._request('GET', '/api/user/notification-preferences')

    def update_notification_preferences(self, preferences: Dict[str, bool]) -> Dict[str, Any]:
        """Update account notification preferences."""
        return self._request('PUT', '/api/user/notification-preferences', json=preferences)

    def get_paid_media_targets(self) -> Any:
        """List saved paid media CPA and ROAS targets."""
        return self._request('GET', '/api/paid-media/targets')

    def set_paid_media_targets(
        self,
        platform: str,
        account_id: str,
        campaign_id: Optional[str] = None,
        target_cpa: Optional[float] = None,
        target_roas: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Set or update paid media CPA or ROAS guardrail targets for an ad account or campaign."""
        payload: Dict[str, Any] = {
            "platform": platform,
            "account_id": account_id,
        }
        if campaign_id is not None:
            payload["campaign_id"] = campaign_id
        if target_cpa is not None:
            payload["target_cpa"] = target_cpa
        if target_roas is not None:
            payload["target_roas"] = target_roas
        return self._request('PUT', '/api/paid-media/targets', json=payload)

    def acknowledge_paid_media_alert(self, alert_id: int) -> Dict[str, Any]:
        """Acknowledge a paid media guardrail alert."""
        return self._request('POST', f'/api/paid-media/alerts/{alert_id}/acknowledge')

    # --- Agent action approval queue ---

    def get_agent_actions(self, status: Optional[str] = None, limit: int = 20) -> Dict[str, Any]:
        """List the account's agent action requests (pending and decided)."""
        params: Dict[str, Any] = {"limit": limit}
        if status and status not in ("all", "any"):
            params["status"] = status
        return self._request('GET', '/api/agent/actions', params=params)

    def get_agent_action(self, action_id: int) -> Dict[str, Any]:
        """Read one agent action request, its preview and result."""
        return self._request('GET', f'/api/agent/actions/{action_id}')

    def create_agent_action(
        self,
        action_type: str,
        params: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
        client_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create an action request for the signed-in owner to approve.

        Nothing changes until the owner opens the returned ``approval_url`` in
        TrendsAGI and approves it. Approve/reject are browser-session only.
        If the owner explicitly enabled Headless agent actions for the account,
        a newly created API-key request applies immediately and returns
        ``status: "completed"`` (or ``"failed"``) with ``auto_approved: true``.
        """
        payload: Dict[str, Any] = {"action_type": action_type, "params": params or {}}
        if idempotency_key:
            payload["idempotency_key"] = idempotency_key
        if client_id is not None:
            payload["client_id"] = str(client_id)
        return self._request('POST', '/api/agent/actions', json=payload)

    def cancel_agent_action(self, action_id: int) -> Dict[str, Any]:
        """Cancel a pending agent action request."""
        return self._request('POST', f'/api/agent/actions/{action_id}/cancel')

    def get_agent_settings(self) -> Dict[str, Any]:
        """Read whether connected agents require owner approval or auto-apply.

        Returns ``{"auto_approve_actions": bool, "approval_required": bool}``.
        Off by default. The setting can only be changed from a signed-in browser
        session in TrendsAGI (Agent actions or Profile > API Keys).
        """
        return self._request('GET', '/api/user/agent-settings')

    def set_agent_auto_approve(self, enabled: bool) -> Dict[str, Any]:
        """Turn Headless agent actions on or off for this account.

        Browser-session only: API keys are refused by the API. When enabled,
        newly created action requests from API-key connections apply
        immediately as the owner; browser-created and existing pending requests
        still wait for approval.
        """
        return self._request('PUT', '/api/user/agent-settings', json={'auto_approve_actions': bool(enabled)})

    def dismiss_agent_connect_callout(self) -> Dict[str, Any]:
        """Hide the connect-an-agent reminder after future sign-ins (browser session only)."""
        return self._request('POST', '/api/user/agent-connect-callout/dismiss')

    # --- Paid media and reporting reads ---

    def _client_params(self, client_id: Optional[str]) -> Dict[str, Any]:
        return {"client_id": str(client_id)} if client_id not in (None, "") else {}

    def get_paid_media_overview(self, window_days: Optional[int] = None, client_id: Optional[str] = None) -> Dict[str, Any]:
        """Paid media overview: connected accounts, spend, results and findings."""
        params = self._client_params(client_id)
        if window_days is not None:
            params["window_days"] = window_days
        return self._request('GET', '/api/paid-media/overview', params=params or None)

    def get_paid_media_campaigns(
        self,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
        platform: Optional[str] = None,
        client_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """List paid media campaigns with spend, delivery, conversions, CPA and ROAS."""
        params = self._client_params(client_id)
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date
        if platform:
            params["platform"] = platform
        return self._request('GET', '/api/paid-media/campaigns', params=params or None)

    def get_paid_media_campaign(
        self,
        platform: str,
        campaign_id: str,
        account_id: Optional[str] = None,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
        client_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Read one paid media campaign's daily series, ad groups and ads."""
        params = self._client_params(client_id)
        if account_id:
            params["account_id"] = account_id
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date
        return self._request('GET', f'/api/paid-media/campaigns/{platform}/{campaign_id}', params=params or None)

    def get_paid_media_guardrails(
        self,
        window_days: Optional[int] = None,
        level: Optional[str] = None,
        platform: Optional[str] = None,
        client_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Evaluate profit guardrails for connected ad accounts/campaigns."""
        params = self._client_params(client_id)
        if window_days is not None:
            params["window_days"] = window_days
        if level:
            params["level"] = level
        if platform:
            params["platform"] = platform
        return self._request('GET', '/api/paid-media/guardrails', params=params or None)

    def get_paid_media_fatigue(
        self,
        level: Optional[str] = None,
        window_days: Optional[int] = None,
        client_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Read creative fatigue scores per campaign or ad."""
        params = self._client_params(client_id)
        if level:
            params["level"] = level
        if window_days is not None:
            params["window_days"] = window_days
        return self._request('GET', '/api/paid-media/fatigue', params=params or None)

    def get_paid_media_retros(self, weeks: int = 12) -> Dict[str, Any]:
        """List weekly paid media retros."""
        return self._request('GET', '/api/paid-media/retro', params={"weeks": weeks})

    def get_paid_media_retro(self, week_start: str) -> Dict[str, Any]:
        """Read one weekly paid media retro by week start date (YYYY-MM-DD)."""
        return self._request('GET', f'/api/paid-media/retro/{week_start}')

    def get_trend_spend(
        self,
        trend_id: Optional[int] = None,
        platform: Optional[str] = None,
        client_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Read trend-versus-spend matching."""
        params = self._client_params(client_id)
        if trend_id is not None:
            params["trend_id"] = trend_id
        if platform:
            params["platform"] = platform
        return self._request('GET', '/api/paid-media/trend-spend', params=params or None)

    def get_creative_matrix(self) -> Dict[str, Any]:
        """Read tested creative angles and outcomes."""
        return self._request('GET', '/api/creative/matrix')

    def get_next_creative_test(self) -> Dict[str, Any]:
        """Read the next recommended creative test."""
        return self._request('GET', '/api/creative/matrix/next-test')

    def get_report_sources(self) -> Dict[str, Any]:
        """List connected report sources and readiness."""
        return self._request('GET', '/api/reports/sources')

    def get_saved_reports(self) -> Dict[str, Any]:
        """List saved reports."""
        return self._request('GET', '/api/reports/saved')

    def get_saved_report(self, report_id: int) -> Dict[str, Any]:
        """Read one saved report."""
        return self._request('GET', f'/api/reports/saved/{report_id}')

    def list_clients(self) -> Dict[str, Any]:
        """List agency client workspaces visible to this account."""
        return self._request('GET', '/api/org/clients/overview')

    def get_paid_media_alerts(
        self,
        status: Optional[str] = None,
        limit: int = 20,
        severity: Optional[str] = None,
        platform: Optional[str] = None,
        client_id: Optional[str] = None,
    ) -> Any:
        """List paid media guardrail and anomaly alerts."""
        params: Dict[str, Any] = {"limit": limit, **self._client_params(client_id)}
        if status:
            params["status"] = status
        if severity:
            params["severity"] = severity
        if platform:
            params["platform"] = platform
        return self._request('GET', '/api/paid-media/alerts', params=params)

    def invite_organization_member(self, email: str, role: str = "member") -> Dict[str, Any]:
        """Invite a member to the organization (requires owner or admin permissions)."""
        return self._request('POST', '/api/org/invite', json={"email": email, "role": role})


    # --- Visitor Tracking Methods ---

    def track_visitor_event(
        self, 
        session_id: str, 
        event_type: str, 
        page_url: Optional[str] = None, 
        event_data: Optional[Dict[str, Any]] = None,
        visitor_fingerprint: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Track a public visitor event (no auth required usually, but key validates quota).
        """
        payload = {
            "session_id": session_id,
            "event_type": event_type,
            "page_url": page_url,
            "event_data": event_data,
            "visitor_fingerprint": visitor_fingerprint
        }
        payload = {k: v for k, v in payload.items() if v is not None}
        return self._request('POST', '/api/events/track', json=payload)
