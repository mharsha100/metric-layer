/**
 * GraphQL schema definitions for the query service.
 */

const { gql } = require('apollo-server-express');

const typeDefs = gql`
  scalar DateTime
  scalar JSON

  type Query {
    # Health check
    health: HealthStatus!
    
    # Metrics queries
    metrics(tenantId: String!, startDate: DateTime!, endDate: DateTime!): Metrics!
    dau(tenantId: String!, date: DateTime!): DAUMetrics!
    mrr(tenantId: String!, yearMonth: String!): MRRMetrics!
    
    # Event queries
    events(
      tenantId: String!
      startDate: DateTime!
      endDate: DateTime!
      eventType: String
      limit: Int = 100
      offset: Int = 0
    ): EventConnection!
    
    # Tenant queries
    tenants: [Tenant!]!
    tenant(id: String!): Tenant
    
    # Analytics queries
    analytics(
      tenantId: String!
      startDate: DateTime!
      endDate: DateTime!
      groupBy: GroupBy = DAY
    ): AnalyticsData!
    
    # Real-time metrics
    realtimeMetrics(tenantId: String!): RealtimeMetrics!
  }

  type HealthStatus {
    status: String!
    timestamp: DateTime!
    service: String!
    version: String!
    uptime: Float!
    dependencies: DependenciesStatus!
  }

  type DependenciesStatus {
    clickhouse: ServiceStatus!
    redis: ServiceStatus!
    s3: ServiceStatus!
  }

  type ServiceStatus {
    status: String!
    responseTime: Float
    lastChecked: DateTime!
  }

  type Metrics {
    tenantId: String!
    period: DateRange!
    summary: MetricsSummary!
    dau: [DAUMetrics!]!
    mrr: [MRRMetrics!]!
    events: EventTypeMetrics!
    performance: PerformanceMetrics!
  }

  type MetricsSummary {
    totalEvents: Int!
    uniqueUsers: Int!
    totalRevenue: Float!
    avgSessionDuration: Float!
    conversionRate: Float!
  }

  type DAUMetrics {
    tenantId: String!
    date: DateTime!
    activeUsers: Int!
    newUsers: Int!
    returningUsers: Int!
    sessions: Int!
    avgSessionDuration: Float!
  }

  type MRRMetrics {
    tenantId: String!
    yearMonth: String!
    totalRevenue: Float!
    monthlyRevenue: Float!
    yearlyRevenue: Float!
    payingUsers: Int!
    avgRevenuePerUser: Float!
    subscriptionBreakdown: [SubscriptionBreakdown!]!
  }

  type SubscriptionBreakdown {
    plan: String!
    subscriptionType: String!
    revenue: Float!
    users: Int!
  }

  type EventTypeMetrics {
    userSignup: EventMetrics!
    userActive: EventMetrics!
    paymentCompleted: EventMetrics!
    onboardingCompleted: EventMetrics!
  }

  type EventMetrics {
    count: Int!
    uniqueUsers: Int!
    conversionRate: Float!
    avgValue: Float
  }

  type PerformanceMetrics {
    avgResponseTime: Float!
    p95ResponseTime: Float!
    errorRate: Float!
    throughput: Float!
  }

  type EventConnection {
    edges: [EventEdge!]!
    pageInfo: PageInfo!
    totalCount: Int!
  }

  type EventEdge {
    node: Event!
    cursor: String!
  }

  type Event {
    eventId: String!
    tenantId: String!
    timestamp: DateTime!
    eventType: String!
    identity: JSON!
    properties: JSON!
    processedAt: DateTime!
    fingerprint: String!
    traceId: String!
    enrichment: EventEnrichment!
  }

  type EventEnrichment {
    hour: Int!
    dayOfWeek: Int!
    isWeekend: Boolean!
    tenantTier: String!
  }

  type PageInfo {
    hasNextPage: Boolean!
    hasPreviousPage: Boolean!
    startCursor: String
    endCursor: String
  }

  type Tenant {
    id: String!
    name: String!
    tier: String!
    status: String!
    createdAt: DateTime!
    lastActive: DateTime!
    metrics: TenantMetrics!
  }

  type TenantMetrics {
    totalEvents: Int!
    activeUsers: Int!
    totalRevenue: Float!
    avgSessionDuration: Float!
  }

  type AnalyticsData {
    tenantId: String!
    period: DateRange!
    groupBy: GroupBy!
    data: [AnalyticsPoint!]!
    summary: AnalyticsSummary!
  }

  type AnalyticsPoint {
    timestamp: DateTime!
    events: Int!
    users: Int!
    revenue: Float!
    sessions: Int!
  }

  type AnalyticsSummary {
    totalEvents: Int!
    totalUsers: Int!
    totalRevenue: Float!
    avgEventsPerDay: Float!
    avgUsersPerDay: Float!
    avgRevenuePerDay: Float!
  }

  type RealtimeMetrics {
    tenantId: String!
    timestamp: DateTime!
    currentHour: HourlyMetrics!
    last24Hours: [HourlyMetrics!]!
    trends: TrendMetrics!
  }

  type HourlyMetrics {
    hour: DateTime!
    events: Int!
    activeUsers: Int!
    signups: Int!
    payments: Int!
    revenue: Float!
  }

  type TrendMetrics {
    eventsTrend: Trend!
    usersTrend: Trend!
    revenueTrend: Trend!
  }

  type Trend {
    direction: TrendDirection!
    percentage: Float!
    value: Float!
  }

  type DateRange {
    startDate: DateTime!
    endDate: DateTime!
  }

  enum GroupBy {
    HOUR
    DAY
    WEEK
    MONTH
  }

  enum TrendDirection {
    UP
    DOWN
    STABLE
  }

  # Mutations (for future use)
  type Mutation {
    # Future mutations for creating custom metrics, dashboards, etc.
    createCustomMetric(input: CreateCustomMetricInput!): CustomMetric!
  }

  input CreateCustomMetricInput {
    name: String!
    description: String!
    query: String!
    tenantId: String!
  }

  type CustomMetric {
    id: String!
    name: String!
    description: String!
    query: String!
    tenantId: String!
    createdAt: DateTime!
  }
`;

module.exports = { typeDefs };
