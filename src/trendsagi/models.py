# File: trendsagi-client/trendsagi/models.py

from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Optional, Any, Dict, Union
from datetime import datetime, date

# --- Base & Helper Models ---
class OrmBaseModel(BaseModel):
    class Config:
        from_attributes = True
        populate_by_name = True  

class PaginationMeta(BaseModel):
    total: Optional[int] = 0
    limit: Optional[int] = 20
    offset: Optional[int] = 0
    period: Optional[str] = None
    sort_by: Optional[str] = None
    order: Optional[str] = None
    search: Optional[str] = None
    category: Optional[str] = None
    region: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


# --- Autocomplete and Categories Models ---

class AutocompleteResult(OrmBaseModel):
    name: str
    category: Optional[str] = None
    volume: Optional[int] = None
    # Support 'suggestion' if backend changes or for compatibility
    suggestion: Optional[str] = None

class AutocompleteResponse(OrmBaseModel):
    # Backend returns 'results' list of objects
    results: List[AutocompleteResult] = Field(default_factory=list)
    
    @property
    def suggestions(self) -> List[str]:
        # Helper to maintain compatibility with test script expectations
        return [r.name for r in self.results]

class CategoryInfo(OrmBaseModel):
    name: str
    trend_count: int = 0
    # Optional fields that might not be in the current backend response
    id: Optional[int] = None
    slug: Optional[str] = None
    description: Optional[str] = None

class CategoryListResponse(OrmBaseModel):
    categories: List[CategoryInfo]


class TrendRegion(OrmBaseModel):
    code: str
    name: str
    trend_count: Optional[int] = None
    last_seen_at: Optional[datetime] = None
    last_volume: Optional[int] = None


class RegionListResponse(OrmBaseModel):
    regions: List[TrendRegion] = Field(default_factory=list)
    meta: Optional[Dict[str, Any]] = None


# --- Trends & Insights Models ---
class TrendItem(OrmBaseModel):
    id: Optional[int] = None # ID might be optional in some contexts (e.g. search results)
    name: Optional[str] = Field(None, alias="title") # Handle 'title' from search results
    volume: Optional[int] = None
    timestamp: Optional[datetime] = None
    category: Optional[str] = None
    region: Optional[str] = None
    region_code: Optional[str] = None
    regions: List[TrendRegion] = Field(default_factory=list)
    sentiment: Optional[str] = None # 'sentiment' in search results
    sentiment_category: Optional[str] = None
    type: Optional[str] = None # 'type' in search results
    
    # Fields below may not be populated in list view by current Go backend
    meta_description: Optional[str] = None
    growth: Optional[float] = None
    previous_volume: Optional[int] = None
    absolute_change: Optional[int] = None
    average_velocity: Optional[float] = Field(None, description="Average velocity (posts/hour) over recent snapshots.")
    trend_stability: Optional[float] = Field(None, description="Standard deviation of volume over recent snapshots. Lower is more stable.")
    overall_trend: Optional[str] = Field(None, description="Qualitative assessment of the trend's direction (growing, declining, stable).")

class TrendListResponse(OrmBaseModel):
    trends: List[TrendItem] = Field(default_factory=list)
    total: Optional[int] = 0
    # Search endpoint returns 'results' instead of 'trends'
    results: Optional[List[TrendItem]] = None
    meta: Optional[PaginationMeta] = None
    
    def model_post_init(self, __context: Any) -> None:
        # Map 'results' to 'trends' if present
        if self.results and not self.trends:
            self.trends = self.results
            self.total = len(self.results)
            
    @model_validator(mode='after')
    def ensure_meta(self):
        if self.meta is None:
            self.meta = PaginationMeta(
                total=self.total or 0,
                limit=len(self.trends) if self.trends else 20,
                offset=0
            )
        return self

class AnalysisResponse(OrmBaseModel):
    task_id: str
    status: str

class TrendMetrics(OrmBaseModel):
    velocity_score: Optional[float] = None
    velocity_1h: Optional[float] = None
    predicted_cpc_usd: Optional[float] = None
    commercial_intent: Optional[float] = None

class PlatformSignal(OrmBaseModel):
    primary_source: Optional[str] = None
    virality_distribution: Dict[str, float] = Field(default_factory=dict)

class AudienceInjection(OrmBaseModel):
    demographics: Dict[str, Any] = Field(default_factory=dict)
    interest_keywords: List[str] = Field(default_factory=list)
    negative_keywords: List[str] = Field(default_factory=list)
    platform_payloads: Dict[str, Any] = Field(default_factory=dict)

class BrandSafety(OrmBaseModel):
    level: Optional[str] = None
    flags: List[str] = Field(default_factory=list)

class AIInsight(OrmBaseModel):
    trend_id: int
    trend_name: Optional[str] = None
    sentiment_summary: Optional[str] = None
    sentiment_category: Optional[str] = None
    key_themes: List[str] = Field(default_factory=list)
    content_brief: Dict[str, Any] = Field(default_factory=dict)
    ad_platform_targeting: Dict[str, Any] = Field(default_factory=dict)
    trend_metrics: Optional[TrendMetrics] = None
    platform_signal: Optional[PlatformSignal] = None
    audience_injection: Optional[AudienceInjection] = None
    brand_safety: Optional[BrandSafety] = None
    crm_and_support_insights: Dict[str, Any] = Field(default_factory=dict)
    overall_topic_category_llm: Optional[str] = None
    analysis_notes: Optional[str] = None
    llm_model_used: Optional[str] = None
    generated_at: Optional[datetime] = None
    usage_count: Optional[int] = None
    usage_limit: Optional[int] = None

class GenerateAIInsightResponse(OrmBaseModel):
    task_id: str
    status: str
    message: Optional[str] = None

class AIInsightTaskStatus(OrmBaseModel):
    status: str
    error: Optional[str] = None

class SnapshotData(OrmBaseModel):
    timestamp: datetime
    volume: Optional[int] = None
    
    @property
    def date(self) -> datetime:
        return self.timestamp

class TrendAnalyticsResponse(OrmBaseModel):
    trend_id: int
    name: str
    period: str
    current_volume: Optional[int] = None
    previous_volume: Optional[int] = None
    volume_change_percent: Optional[float] = None
    data: List[SnapshotData] = Field(default_factory=list)
    velocity_per_hour: Optional[float] = None
    velocity_trend: Optional[str] = None

# --- Custom Report Models ---
class ReportMeta(OrmBaseModel):
    row_count: int
    limit_applied: Optional[int] = None
    time_period: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    usage_count: Optional[int] = None
    usage_limit: Optional[int] = None

class CustomReport(OrmBaseModel):
    columns: List[str]
    rows: List[Dict[str, Any]]
    meta: ReportMeta

# --- Intelligence Suite Models ---
class RecommendationEvidence(OrmBaseModel):
    """A measured or structured signal supporting a recommendation."""

    metric: str
    label: str
    value: Any
    unit: Optional[str] = None
    interpretation: Optional[str] = None
    source: str
    source_url: Optional[str] = None
    observed_at: Optional[datetime] = None


class RecommendationConfidence(OrmBaseModel):
    """Evidence completeness metadata, not a predicted outcome probability."""

    score: int = Field(ge=0, le=100)
    level: str
    method: str
    reasons: List[str] = Field(default_factory=list)
    missing_signals: List[str] = Field(default_factory=list)


class RecommendationExpectedBenefit(OrmBaseModel):
    outcome: str
    basis: str
    measurement: str


class RecommendationUrgency(OrmBaseModel):
    level: str
    window: str
    reason: str


class RecommendationDataQuality(OrmBaseModel):
    status: str
    freshness: str
    snapshot_at: Optional[datetime] = None
    evidence_count: int = Field(ge=0)
    missing_signals: List[str] = Field(default_factory=list)


class RecommendationDecisionBrief(OrmBaseModel):
    """The recommendation's evidence, timing, expected value, and next actions."""

    why_now: str
    evidence: List[RecommendationEvidence] = Field(default_factory=list)
    confidence: RecommendationConfidence
    expected_benefit: RecommendationExpectedBenefit
    urgency: RecommendationUrgency
    next_steps: List[str] = Field(default_factory=list)
    data_quality: RecommendationDataQuality
    actionable: bool


class Recommendation(OrmBaseModel):
    id: int
    user_id: int
    type: str
    title: str
    details: str
    # Older API records may contain an integer while current records use a string.
    source_trend_id: Optional[Union[str, int]] = None
    source_trend_name: Optional[str] = None
    priority: str
    status: str
    created_at: datetime
    updated_at: datetime
    user_feedback: Optional[str] = None
    # Optional so SDK 0.9 remains compatible with older API deployments and fixtures.
    decision_brief: Optional[RecommendationDecisionBrief] = None

class RecommendationListResponse(OrmBaseModel):
    recommendations: List[Recommendation]
    meta: PaginationMeta

# --- Intelligence Models ---

class UsageInfo(OrmBaseModel):
    count: int
    limit: int

class CrisisEvent(OrmBaseModel):
    id: int
    user_id: int
    title: str
    summary: str
    severity: str
    status: str
    detected_at: datetime
    source_keywords: Optional[List[str]] = None
    impacted_entity: Optional[str] = None
    created_at: datetime
    updated_at: datetime

class CrisisEventListResponse(OrmBaseModel):
    events: List[CrisisEvent]
    meta: PaginationMeta

# --- Financial Data Models ---
class FinancialNews(OrmBaseModel):
    id: int
    title: str
    summary: str
    source_timestamp: Optional[str] = None
    sentiment: Optional[str] = None
    company: Optional[str] = None
    created_at: datetime
    status: Optional[str] = None

class FinancialPressRelease(OrmBaseModel):
    id: int
    company: str
    title: str
    summary: str
    source_timestamp: Optional[str] = None
    sentiment: Optional[str] = None
    created_at: datetime
    status: Optional[str] = None

class EarningsReport(OrmBaseModel):
    id: int
    company: str
    period: str
    revenue: Optional[str] = None
    earnings_per_share: Optional[str] = None
    guidance_update: Optional[str] = None
    source_timestamp: Optional[str] = None
    sentiment: Optional[str] = None
    created_at: datetime
    status: Optional[str] = None

class IPONews(OrmBaseModel):
    id: int
    company: str
    symbol: Optional[str] = None
    status: Optional[str] = None
    filing_date: Optional[str] = None
    expected_trade_date: Optional[str] = None
    created_at: datetime
    status: Optional[str] = None

class MarketSentiment(OrmBaseModel):
    id: int
    sentiment: str
    drivers: Optional[List[str]] = None
    source_timestamp: Optional[str] = None
    created_at: datetime
    status: Optional[str] = None


class ForexFactoryEvent(OrmBaseModel):
    id: int
    event_at: datetime  
    currency: str
    impact: Optional[str] = None
    event_name: str
    actual: Optional[str] = None
    forecast: Optional[str] = None
    previous: Optional[str] = None
    updated_at: datetime
    @property
    def event_date(self) -> str:
        return self.event_at.strftime('%Y-%m-%d')

    @property
    def event_time(self) -> str:
        return self.event_at.strftime('%H:%M:%S %Z') 

class FinancialDataResponse(OrmBaseModel):
    market_sentiment: Optional[MarketSentiment] = None
    earnings_reports: List[EarningsReport] = Field(default_factory=list)
    financial_news: List[FinancialNews] = Field(default_factory=list)
    financial_press_releases: List[FinancialPressRelease] = Field(default_factory=list)
    ipo_filings_news: List[IPONews] = Field(default_factory=list)
    forex_factory_events: List[ForexFactoryEvent] = Field(default_factory=list) 

class CombinedReleaseResponse(OrmBaseModel):
    id: str
    title: str
    published_at: str
    source: str
    source_id: Optional[str] = None

class HomepageEarningsReportResponse(OrmBaseModel):
    id: int
    company: str
    source_timestamp: Optional[datetime] = None
    report_time_of_day: str
    period: str

class HomepageIPONewsResponse(OrmBaseModel):
    id: int
    company: str
    symbol: str
    status: str
    expected_trade_date: str

class HomepageDataEvent(OrmBaseModel):
    id: int
    type: str
    title: str
    company: Optional[str] = None
    summary: Optional[str] = None
    timestamp: Optional[Union[datetime, str]] = None
    sentiment: Optional[str] = None

class HomepageFinancialDataResponse(OrmBaseModel):
    recent_events: List[HomepageDataEvent] = Field(default_factory=list)
    last_updated: Optional[datetime] = None
    
    # Backward compatibility properties
    @property
    def earnings_reports(self) -> List[HomepageEarningsReportResponse]:
        return [
            HomepageEarningsReportResponse(
                id=e.id, company=e.company or "Unknown", 
                source_timestamp=e.timestamp if isinstance(e.timestamp, datetime) else None, 
                report_time_of_day="Unknown", period="Unknown"
            ) for e in self.recent_events if e.type == 'earnings'
        ]

    @property
    def releases(self) -> List[CombinedReleaseResponse]:
        return [
            CombinedReleaseResponse(
                id=str(e.id), title=e.title, published_at=str(e.timestamp), source="Unknown"
            ) for e in self.recent_events if e.type in ['news', 'press_release']
        ]

    @property
    def ipo_filings_news(self) -> List[HomepageIPONewsResponse]:
        return [
             HomepageIPONewsResponse(
                id=e.id, company=e.company or "Unknown", symbol="N/A", status="Active", expected_trade_date="Unknown"
            ) for e in self.recent_events if e.type == 'ipo'
        ]

# --- User & Account Management Models ---
class TopicInterest(OrmBaseModel):
    id: int
    user_id: int
    keyword: Optional[str] = None
    alert_condition_type: str
    volume_threshold_value: Optional[int] = None
    percentage_growth_value: Optional[float] = None
    created_at: datetime
    status: Optional[str] = None

# --- Export Models ---

class ExportConfig(OrmBaseModel):
    id: int
    user_id: int
    destination: str  # 'aws', 'gcp', 'email'
    config: Dict[str, Any]
    schedule: str # 'daily', 'weekly'
    schedule_time: str
    is_active: bool
    selected_fields: List[str]
    created_at: datetime
    updated_at: datetime

class ExportHistory(OrmBaseModel):
    id: int
    config_id: Optional[int] = None
    status: str
    file_url: Optional[str] = None
    row_count: Optional[int] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

class ExportHistoryListResponse(OrmBaseModel):
    history: List[ExportHistory]
    meta: Optional[PaginationMeta] = None

class ExportRunResponse(OrmBaseModel):
    success: bool
    message: Optional[str] = None
    execution_log_id: Optional[int] = None
    # Compatibility with old model
    status: Optional[str] = None 
    
    def model_post_init(self, __context: Any) -> None:
        if self.success and not self.status:
            self.status = "success"

class DashboardStats(OrmBaseModel):
    active_trends: int
    alerts_today: int
    topic_interests: int
    avg_growth: Optional[float] = None

class Notification(OrmBaseModel):
    id: int
    title: str
    message: str
    type: str # Backend uses 'type'
    is_read: bool
    created_at: datetime
    status: Optional[str] = None
    read_at: Optional[datetime] = None
    data: Optional[Dict[str, Any]] = None
    
    @property
    def notification_type(self) -> str:
        return self.type

class DashboardOverview(OrmBaseModel):
    stats: DashboardStats = Field(default_factory=lambda: DashboardStats(active_trends=0, alerts_today=0, topic_interests=0))
    top_trends: List[TrendItem] = Field(default_factory=list)
    recent_alerts: List[Notification] = Field(default_factory=list)
    # Handle "status": "ok" case
    status: Optional[str] = None
    
    @field_validator('stats', mode='before')
    @classmethod
    def set_stats_default(cls, v):
        if v is None:
            return DashboardStats(active_trends=0, alerts_today=0, topic_interests=0)
        return v

class NotificationListResponse(OrmBaseModel):
    notifications: List[Notification] = Field(default_factory=list)
    unread_count: Optional[int] = 0 # Might be missing in backend response

    @model_validator(mode='before')
    @classmethod
    def set_unread_count_default(cls, data):
        if isinstance(data, dict) and "unread_count" not in data:
            notifications = data.get("notifications") or []
            try:
                unread_count = sum(1 for n in notifications if not n.get("is_read", False))
            except Exception:
                unread_count = 0
            data["unread_count"] = unread_count
        return data

# --- Public Information & Status Models ---
class SessionInfoResponse(OrmBaseModel):
    country: str

class SubscriptionPlan(OrmBaseModel):
    id: int
    name: str
    description: Optional[str] = None
    price_monthly: Optional[Union[Dict[str, float], float, int]] = None
    price_yearly: Optional[Union[Dict[str, float], float, int]] = None
    is_custom: bool
    features: Optional[Dict[str, Any]] = Field(default_factory=dict)

class ComponentStatus(OrmBaseModel):
    name: str
    status: str
    description: Optional[str] = None

class StatusPage(OrmBaseModel):
    overall_status: str
    last_updated: datetime
    components: List[ComponentStatus]

class StatusHistoryResponse(OrmBaseModel):
    uptime_percentages: Dict[str, float]
    daily_statuses: Dict[str, Dict[str, str]]


# --- Blog Models ---

class BlogPost(OrmBaseModel):
    id: int
    title: str
    slug: str
    excerpt: Optional[str] = None
    cover_image: Optional[str] = None
    published_at: datetime
    author_name: Optional[str] = None
    reading_time_minutes: int = 0
    content: Optional[str] = None  # Full content included in single post view

class BlogPostListResponse(OrmBaseModel):
    posts: List[BlogPost] = Field(default_factory=list)
    meta: Optional[PaginationMeta] = None


# --- User Profile & API Keys Models ---

class UserSubscription(OrmBaseModel):
    plan_name: Optional[str] = None
    status: Optional[str] = None
    current_period_end: Optional[datetime] = None
    cancel_at_period_end: bool = False

class UserProfile(OrmBaseModel):
    id: int
    email: str
    full_name: Optional[str] = None
    is_active: bool = True
    is_verified: Optional[bool] = None
    organization_role: Optional[str] = None
    subscription: Optional[UserSubscription] = None
    avatar_url: Optional[str] = None
    created_at: Optional[datetime] = None

class ApiKey(OrmBaseModel):
    id: int
    name: str
    prefix: Optional[str] = None
    created_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None
    permissions: List[str] = Field(default_factory=list)
    is_active: bool = True

class ApiKeyCreateResponse(OrmBaseModel):
    id: int
    name: str
    key: Optional[str] = Field(None, alias="api_key")  # Full key only on creation
    prefix: Optional[str] = None
    created_at: Optional[datetime] = None

class ApiKeyListResponse(OrmBaseModel):
    keys: List[ApiKey]

class ApiUsageSummary(OrmBaseModel):
    plan_daily_limit: Optional[int] = None
    requests_today: Optional[int] = None
    remaining_today: Optional[int] = None
    total_requests_last_30_days: Optional[int] = None
    cost_estimated_today: Optional[float] = None

class ApiUsageDaily(OrmBaseModel):
    date: date
    request_count: int

class ApiUsageResponse(OrmBaseModel):
    summary: Optional[ApiUsageSummary] = None
    daily_usage: List[ApiUsageDaily] = Field(default_factory=list)
    # Allow raw dict format from API
    total_requests_last_30_days: Optional[int] = None
    cost_estimated_today: Optional[float] = None


# --- Organization Models ---

class OrgMember(OrmBaseModel):
    id: int
    email: str
    full_name: Optional[str] = None
    role: Optional[str] = None
    joined_at: Optional[datetime] = None
    user_id: Optional[int] = None

class OrgMemberListResponse(OrmBaseModel):
    members: List[OrgMember]

class OrgInvite(OrmBaseModel):
    id: int
    email: str
    role: str
    invited_by_email: Optional[str] = None
    status: str
    created_at: datetime
    expires_at: datetime

class OrgInviteListResponse(OrmBaseModel):
    invites: List[OrgInvite]

    
# --- Integration Models ---

class WebhookSubscription(OrmBaseModel):
    id: int
    target_url: str
    events: List[str]
    is_active: bool
    secret: Optional[str] = None # Partial/masked usually
    created_at: datetime
    failure_count: int = 0

class WebhookListResponse(OrmBaseModel):
    webhooks: List[WebhookSubscription]

class SlackStatus(OrmBaseModel):
    is_connected: Optional[bool] = Field(None, alias="is_active")
    is_active: Optional[bool] = None
    team_name: Optional[str] = None
    channel: Optional[str] = None
    channel_id: Optional[str] = None
    configuration_url: Optional[str] = None
    new_trend_alerts: Optional[bool] = None


# --- Deep Dive, Dossier, Discovery and Social Evidence models ---

class DossierEntity(OrmBaseModel):
    subject_identified: bool = False
    subject: Optional[str] = None
    subject_type: Optional[str] = None
    definition: Optional[str] = None
    aliases: List[str] = Field(default_factory=list)
    authoritative_url: Optional[str] = None
    confidence: float = 0.0
    other_meanings: List[str] = Field(default_factory=list)


class DossierCoverage(OrmBaseModel):
    status: Optional[str] = None
    source_count: int = 0
    domain_count: int = 0
    dated_count: int = 0
    freshest_at: Optional[str] = None
    oldest_at: Optional[str] = None
    high_authority: int = 0
    mid_authority: int = 0
    low_authority: int = 0
    captured_at: Optional[datetime] = None


class DossierEvent(OrmBaseModel):
    at: Optional[str] = None
    headline: str
    detail: Optional[str] = None
    event_type: Optional[str] = None
    source_n: Optional[int] = None
    source_url: Optional[str] = None
    source_title: Optional[str] = None


class DossierChannel(OrmBaseModel):
    platform: Optional[str] = None
    name: str
    url: Optional[str] = None
    channel_type: Optional[str] = None
    evidence_n: Optional[int] = None
    source_url: Optional[str] = None


class DossierSerpResult(OrmBaseModel):
    query: Optional[str] = None
    title: str
    url: str
    site: Optional[str] = None
    published: Optional[str] = None
    format: Optional[str] = None
    angle: Optional[str] = None


class DossierContentLandscape(OrmBaseModel):
    queries: List[str] = Field(default_factory=list)
    results: List[DossierSerpResult] = Field(default_factory=list)
    questions: List[str] = Field(default_factory=list)
    gaps: List[str] = Field(default_factory=list)
    outline: List[str] = Field(default_factory=list)


class DossierBrand(OrmBaseModel):
    name: str
    presence: Optional[str] = None
    sentiment: Optional[str] = None
    source_n: Optional[int] = None
    source_url: Optional[str] = None


class DossierProduct(OrmBaseModel):
    name: str
    marketplace: Optional[str] = None
    price: Optional[str] = None
    source_n: Optional[int] = None
    source_url: Optional[str] = None


class DossierDelta(OrmBaseModel):
    previous_captured_at: Optional[datetime] = None
    new_events: List[DossierEvent] = Field(default_factory=list)
    new_channels: List[DossierChannel] = Field(default_factory=list)
    new_brands: List[DossierBrand] = Field(default_factory=list)


class TrendDossier(OrmBaseModel):
    trend_id: int
    status: str
    prompt_version: Optional[str] = None
    model: Optional[str] = None
    captured_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    entity: Optional[DossierEntity] = None
    coverage: Optional[DossierCoverage] = None
    timeline: List[DossierEvent] = Field(default_factory=list)
    channels: List[DossierChannel] = Field(default_factory=list)
    content_landscape: Optional[DossierContentLandscape] = None
    brands: List[DossierBrand] = Field(default_factory=list)
    products: List[DossierProduct] = Field(default_factory=list)
    delta: Optional[DossierDelta] = None


class DiscoveredTrend(OrmBaseModel):
    source: Optional[str] = None
    region: Optional[str] = None
    label: str
    rank: Optional[int] = None
    first_seen_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    seen_count: Optional[int] = None
    matched_trend_id: Optional[int] = None
    matched_name: Optional[str] = None


class TrendDiscoveryListResponse(OrmBaseModel):
    discoveries: List[DiscoveredTrend] = Field(default_factory=list)


class SearchDemandPoint(OrmBaseModel):
    captured_at: Optional[str] = None
    interest: int = 0


class RelatedQueryItem(OrmBaseModel):
    query: str
    kind: Optional[str] = None
    score: Optional[int] = None


class SearchDemandResponse(OrmBaseModel):
    geo: Optional[str] = None
    query: Optional[str] = None
    label: Optional[str] = None
    series: List[SearchDemandPoint] = Field(default_factory=list)
    related: List[RelatedQueryItem] = Field(default_factory=list)
    divergence: Optional[str] = None


class AdCreativeItem(OrmBaseModel):
    platform: Optional[str] = None
    advertiser: Optional[str] = None
    ad_id: str
    headline: Optional[str] = None
    body: Optional[str] = None
    cta: Optional[str] = None
    landing_url: Optional[str] = None
    started_at: Optional[str] = None
    source_url: Optional[str] = None
    angle: Optional[str] = None


class CreatorLeaderboardRow(OrmBaseModel):
    screen_name: str
    followers_count: Optional[int] = None
    posts: int = 0
    latest_post_snippet: Optional[str] = None
    profile_url: Optional[str] = None


class CreatorLeaderboardResponse(OrmBaseModel):
    trend_id: int
    label: Optional[str] = None
    creators: List[CreatorLeaderboardRow] = Field(default_factory=list)


class BrandMomentumRow(OrmBaseModel):
    name: str
    mentions: int = 0
    share: float = 0.0
    sentiment: Optional[str] = None
    delta: Optional[float] = None
    sparkline: List[int] = Field(default_factory=list)


class BrandSnapshotRow(OrmBaseModel):
    name: str
    presence: Optional[str] = None
    sentiment: Optional[str] = None
    source_url: Optional[str] = None


class BrandMomentumResponse(OrmBaseModel):
    window: Optional[str] = None
    captures: int = 0
    label: Optional[str] = None
    brands: List[BrandMomentumRow] = Field(default_factory=list)
    snapshot_brands: List[BrandSnapshotRow] = Field(default_factory=list)


class DeepDiveCreditsRemaining(OrmBaseModel):
    included: int = 0
    purchased: int = 0
    resets_at: Optional[str] = None
    daily_used: int = 0
    daily_limit: int = 0


class DeepDiveTopup(OrmBaseModel):
    plan: Optional[str] = None
    packs: Optional[Any] = None
    headline: Optional[str] = None
    body: Optional[str] = None
    upgrade_plan: Optional[str] = None
    upgrade_label: Optional[str] = None
    fallback_copy: Optional[str] = None


class EnrichTrendResponse(OrmBaseModel):
    trend_id: Optional[int] = None
    request_id: Optional[str] = None
    status: Optional[str] = None
    credits_charged: int = 0
    credits_remaining: Optional[DeepDiveCreditsRemaining] = None
    data: Dict[str, Any] = Field(default_factory=dict)
    search_demand: Optional[SearchDemandResponse] = None
    ads: List[AdCreativeItem] = Field(default_factory=list)
    creators: Optional[CreatorLeaderboardResponse] = None
    quality: Optional[Dict[str, Any]] = None
    refreshed_at: Optional[str] = None
    cache_age_seconds: Optional[int] = None
    message: Optional[str] = None
    topup: Optional[DeepDiveTopup] = None


class AskTrendCitation(OrmBaseModel):
    n: int
    title: str
    url: Optional[str] = None
    source_type: Optional[str] = None


class AskTrendEvidence(OrmBaseModel):
    kind: Optional[str] = None
    label: Optional[str] = None
    count: int = 0


class AskTrendResponse(OrmBaseModel):
    answer: str
    citations: List[AskTrendCitation] = Field(default_factory=list)
    grounded: bool = False
    generated_at: Optional[str] = None
    evidence: List[AskTrendEvidence] = Field(default_factory=list)
    follow_ups: List[str] = Field(default_factory=list)
    insufficient_evidence_reason: Optional[str] = None


class SocialEvidenceIncludedCredits(OrmBaseModel):
    remaining: int = 0
    total: int = 0
    resets_at: Optional[str] = None


class SocialEvidencePurchasedCredits(OrmBaseModel):
    remaining: int = 0


class SocialEvidenceCreditPack(OrmBaseModel):
    id: str
    credits: int = 0
    price: Optional[str] = None
    lookup_key: Optional[str] = None
    apple_product_id: Optional[str] = None


class SocialEvidenceUpsell(OrmBaseModel):
    headline: Optional[str] = None
    body: Optional[str] = None
    primary_pack: Optional[str] = None
    upgrade_plan: Optional[str] = None
    upgrade_label: Optional[str] = None
    fallback_copy: Optional[str] = None


class SocialEvidenceCreditBalance(OrmBaseModel):
    plan: Optional[str] = None
    included: SocialEvidenceIncludedCredits = Field(default_factory=SocialEvidenceIncludedCredits)
    purchased: SocialEvidencePurchasedCredits = Field(default_factory=SocialEvidencePurchasedCredits)
    packs: List[SocialEvidenceCreditPack] = Field(default_factory=list)
    upsell: SocialEvidenceUpsell = Field(default_factory=SocialEvidenceUpsell)


class SocialEvidenceCreditsRemaining(OrmBaseModel):
    included: int = 0
    purchased: int = 0
    resets_at: Optional[str] = None


class SocialEvidenceQuality(OrmBaseModel):
    completeness: Optional[str] = None
    as_of: Optional[str] = None
    source_count: int = 0
    sections_present: int = 0


class SocialEvidenceSection(OrmBaseModel):
    present: bool = False
    sample_size: int = 0
    items: List[Any] = Field(default_factory=list)
    tags: List[Dict[str, Any]] = Field(default_factory=list)
    themes: List[Dict[str, Any]] = Field(default_factory=list)
    angle_groups: List[Dict[str, Any]] = Field(default_factory=list)
    source_count: Optional[int] = None


class SocialEvidenceReport(OrmBaseModel):
    trend_id: int
    status: str
    refreshed_at: Optional[str] = None
    credits_charged: int = 0
    credits_remaining: SocialEvidenceCreditsRemaining = Field(default_factory=SocialEvidenceCreditsRemaining)
    sections: Dict[str, SocialEvidenceSection] = Field(default_factory=dict)
    quality: SocialEvidenceQuality = Field(default_factory=SocialEvidenceQuality)
    topup: Optional[SocialEvidenceUpsell] = None
    message: Optional[str] = None
    error_code: Optional[str] = None


class SocialEvidenceCheckoutResponse(OrmBaseModel):
    checkout_url: str
    session_id: Optional[str] = None
    pack: Optional[SocialEvidenceCreditPack] = None
