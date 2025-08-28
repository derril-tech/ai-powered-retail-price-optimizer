import { Injectable, Logger } from '@nestjs/common';
import { ClickHouseService } from './clickhouse.service';

export interface KpiMetrics {
  totalRevenue: number;
  totalOrders: number;
  averageOrderValue: number;
  conversionRate: number;
  profitMargin: number;
  priceChangeCount: number;
  optimizationRuns: number;
}

export interface TimeSeriesData {
  date: string;
  value: number;
  metric: string;
}

export interface ProductPerformance {
  productId: string;
  productName: string;
  variantId: string;
  variantName: string;
  revenue: number;
  orders: number;
  averagePrice: number;
  profitMargin: number;
  priceElasticity: number;
  demandForecast: number;
}

export interface OptimizationImpact {
  recommendationId: string;
  productId: string;
  variantId: string;
  currentPrice: number;
  recommendedPrice: number;
  priceChange: number;
  priceChangePercent: number;
  projectedRevenue: number;
  projectedProfit: number;
  revenueUplift: number;
  profitUplift: number;
  confidence: number;
}

export interface ElasticityAnalysis {
  productId: string;
  variantId: string;
  elasticity: number;
  confidenceInterval: [number, number];
  significance: number;
  sampleSize: number;
  lastUpdated: string;
}

@Injectable()
export class AnalyticsService {
  private readonly logger = new Logger(AnalyticsService.name);

  constructor(private clickhouseService: ClickHouseService) {}

  async getKpiMetrics(organizationId: string, dateRange: { start: string; end: string }): Promise<KpiMetrics> {
    const sql = `
      SELECT 
        SUM(revenue) as totalRevenue,
        COUNT(DISTINCT order_id) as totalOrders,
        AVG(revenue) as averageOrderValue,
        COUNT(DISTINCT order_id) / COUNT(DISTINCT session_id) as conversionRate,
        SUM(revenue - cost) / SUM(revenue) as profitMargin,
        COUNT(DISTINCT CASE WHEN price_changed = 1 THEN variant_id END) as priceChangeCount,
        COUNT(DISTINCT optimization_id) as optimizationRuns
      FROM order_events 
      WHERE organization_id = {organizationId:String}
        AND event_date BETWEEN {startDate:String} AND {endDate:String}
    `;

    const result = await this.clickhouseService.query(sql, {
      organizationId,
      startDate: dateRange.start,
      endDate: dateRange.end,
    });

    const data = result.data[0] || {};
    return {
      totalRevenue: parseFloat(data.totalRevenue) || 0,
      totalOrders: parseInt(data.totalOrders) || 0,
      averageOrderValue: parseFloat(data.averageOrderValue) || 0,
      conversionRate: parseFloat(data.conversionRate) || 0,
      profitMargin: parseFloat(data.profitMargin) || 0,
      priceChangeCount: parseInt(data.priceChangeCount) || 0,
      optimizationRuns: parseInt(data.optimizationRuns) || 0,
    };
  }

  async getRevenueTimeSeries(
    organizationId: string,
    dateRange: { start: string; end: string },
    granularity: 'hour' | 'day' | 'week' | 'month' = 'day'
  ): Promise<TimeSeriesData[]> {
    const timeFormat = granularity === 'hour' ? '%Y-%m-%d %H:00:00' : 
                      granularity === 'day' ? '%Y-%m-%d' :
                      granularity === 'week' ? '%Y-%u' : '%Y-%m';

    const sql = `
      SELECT 
        formatDateTime(event_date, '${timeFormat}') as date,
        SUM(revenue) as value,
        'revenue' as metric
      FROM order_events 
      WHERE organization_id = {organizationId:String}
        AND event_date BETWEEN {startDate:String} AND {endDate:String}
      GROUP BY date
      ORDER BY date
    `;

    const result = await this.clickhouseService.query(sql, {
      organizationId,
      startDate: dateRange.start,
      endDate: dateRange.end,
    });

    return result.data.map(row => ({
      date: row.date,
      value: parseFloat(row.value) || 0,
      metric: row.metric,
    }));
  }

  async getProductPerformance(
    organizationId: string,
    dateRange: { start: string; end: string },
    limit: number = 50
  ): Promise<ProductPerformance[]> {
    const sql = `
      SELECT 
        p.product_id,
        p.product_name,
        p.variant_id,
        p.variant_name,
        SUM(o.revenue) as revenue,
        COUNT(DISTINCT o.order_id) as orders,
        AVG(o.unit_price) as averagePrice,
        SUM(o.revenue - o.cost) / SUM(o.revenue) as profitMargin,
        e.elasticity as priceElasticity,
        d.forecast as demandForecast
      FROM order_events o
      LEFT JOIN (
        SELECT DISTINCT product_id, product_name, variant_id, variant_name
        FROM product_events
        WHERE organization_id = {organizationId:String}
      ) p ON o.product_id = p.product_id AND o.variant_id = p.variant_id
      LEFT JOIN elasticities e ON o.product_id = e.product_id AND o.variant_id = e.variant_id
      LEFT JOIN demand_models d ON o.product_id = d.product_id AND o.variant_id = d.variant_id
      WHERE o.organization_id = {organizationId:String}
        AND o.event_date BETWEEN {startDate:String} AND {endDate:String}
      GROUP BY p.product_id, p.product_name, p.variant_id, p.variant_name, e.elasticity, d.forecast
      ORDER BY revenue DESC
      LIMIT {limit:UInt32}
    `;

    const result = await this.clickhouseService.query(sql, {
      organizationId,
      startDate: dateRange.start,
      endDate: dateRange.end,
      limit,
    });

    return result.data.map(row => ({
      productId: row.product_id,
      productName: row.product_name,
      variantId: row.variant_id,
      variantName: row.variant_name,
      revenue: parseFloat(row.revenue) || 0,
      orders: parseInt(row.orders) || 0,
      averagePrice: parseFloat(row.averagePrice) || 0,
      profitMargin: parseFloat(row.profitMargin) || 0,
      priceElasticity: parseFloat(row.priceElasticity) || 0,
      demandForecast: parseFloat(row.demandForecast) || 0,
    }));
  }

  async getOptimizationImpact(
    organizationId: string,
    dateRange: { start: string; end: string }
  ): Promise<OptimizationImpact[]> {
    const sql = `
      SELECT 
        r.recommendation_id,
        r.product_id,
        r.variant_id,
        r.current_price,
        r.recommended_price,
        r.recommended_price - r.current_price as price_change,
        (r.recommended_price - r.current_price) / r.current_price * 100 as price_change_percent,
        r.projected_revenue,
        r.projected_profit,
        r.projected_revenue - r.current_revenue as revenue_uplift,
        r.projected_profit - r.current_profit as profit_uplift,
        r.confidence
      FROM optimization_events r
      WHERE r.organization_id = {organizationId:String}
        AND r.created_at BETWEEN {startDate:String} AND {endDate:String}
        AND r.status = 'approved'
      ORDER BY r.projected_profit DESC
    `;

    const result = await this.clickhouseService.query(sql, {
      organizationId,
      startDate: dateRange.start,
      endDate: dateRange.end,
    });

    return result.data.map(row => ({
      recommendationId: row.recommendation_id,
      productId: row.product_id,
      variantId: row.variant_id,
      currentPrice: parseFloat(row.current_price) || 0,
      recommendedPrice: parseFloat(row.recommended_price) || 0,
      priceChange: parseFloat(row.price_change) || 0,
      priceChangePercent: parseFloat(row.price_change_percent) || 0,
      projectedRevenue: parseFloat(row.projected_revenue) || 0,
      projectedProfit: parseFloat(row.projected_profit) || 0,
      revenueUplift: parseFloat(row.revenue_uplift) || 0,
      profitUplift: parseFloat(row.profit_uplift) || 0,
      confidence: parseFloat(row.confidence) || 0,
    }));
  }

  async getElasticityAnalysis(
    organizationId: string,
    productIds?: string[]
  ): Promise<ElasticityAnalysis[]> {
    let sql = `
      SELECT 
        product_id,
        variant_id,
        elasticity,
        confidence_lower,
        confidence_upper,
        significance,
        sample_size,
        updated_at
      FROM elasticities
      WHERE organization_id = {organizationId:String}
    `;

    const params: any = { organizationId };

    if (productIds && productIds.length > 0) {
      sql += ` AND product_id IN (${productIds.map((_, i) => `{productId${i}:String}`).join(',')})`;
      productIds.forEach((id, i) => {
        params[`productId${i}`] = id;
      });
    }

    sql += ` ORDER BY updated_at DESC`;

    const result = await this.clickhouseService.query(sql, params);

    return result.data.map(row => ({
      productId: row.product_id,
      variantId: row.variant_id,
      elasticity: parseFloat(row.elasticity) || 0,
      confidenceInterval: [
        parseFloat(row.confidence_lower) || 0,
        parseFloat(row.confidence_upper) || 0,
      ],
      significance: parseFloat(row.significance) || 0,
      sampleSize: parseInt(row.sample_size) || 0,
      lastUpdated: row.updated_at,
    }));
  }

  async getPriceChangeHistory(
    organizationId: string,
    productId: string,
    variantId: string,
    dateRange: { start: string; end: string }
  ): Promise<TimeSeriesData[]> {
    const sql = `
      SELECT 
        formatDateTime(event_date, '%Y-%m-%d') as date,
        AVG(new_price) as value,
        'price' as metric
      FROM price_events
      WHERE organization_id = {organizationId:String}
        AND product_id = {productId:String}
        AND variant_id = {variantId:String}
        AND event_date BETWEEN {startDate:String} AND {endDate:String}
      GROUP BY date
      ORDER BY date
    `;

    const result = await this.clickhouseService.query(sql, {
      organizationId,
      productId,
      variantId,
      startDate: dateRange.start,
      endDate: dateRange.end,
    });

    return result.data.map(row => ({
      date: row.date,
      value: parseFloat(row.value) || 0,
      metric: row.metric,
    }));
  }

  async getCompetitorAnalysis(
    organizationId: string,
    productId: string,
    dateRange: { start: string; end: string }
  ): Promise<TimeSeriesData[]> {
    const sql = `
      SELECT 
        formatDateTime(event_date, '%Y-%m-%d') as date,
        AVG(competitor_price) as value,
        'competitor_price' as metric
      FROM competitor_events
      WHERE organization_id = {organizationId:String}
        AND product_id = {productId:String}
        AND event_date BETWEEN {startDate:String} AND {endDate:String}
      GROUP BY date
      ORDER BY date
    `;

    const result = await this.clickhouseService.query(sql, {
      organizationId,
      productId,
      startDate: dateRange.start,
      endDate: dateRange.end,
    });

    return result.data.map(row => ({
      date: row.date,
      value: parseFloat(row.value) || 0,
      metric: row.metric,
    }));
  }
}
