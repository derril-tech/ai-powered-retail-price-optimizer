import {
  Controller,
  Get,
  Query,
  Param,
  UseGuards,
  Request,
  ParseIntPipe,
  ValidationPipe,
} from '@nestjs/common';
import {
  ApiTags,
  ApiOperation,
  ApiResponse,
  ApiQuery,
  ApiParam,
  ApiBearerAuth,
} from '@nestjs/swagger';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { AnalyticsService } from './analytics.service';
import { ClickHouseService } from './clickhouse.service';

export class DateRangeDto {
  start: string;
  end: string;
}

export class KpiMetricsResponse {
  totalRevenue: number;
  totalOrders: number;
  averageOrderValue: number;
  conversionRate: number;
  profitMargin: number;
  priceChangeCount: number;
  optimizationRuns: number;
}

export class TimeSeriesResponse {
  date: string;
  value: number;
  metric: string;
}

export class ProductPerformanceResponse {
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

export class OptimizationImpactResponse {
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

export class ElasticityAnalysisResponse {
  productId: string;
  variantId: string;
  elasticity: number;
  confidenceInterval: [number, number];
  significance: number;
  sampleSize: number;
  lastUpdated: string;
}

@ApiTags('Analytics')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard)
@Controller('v1/analytics')
export class AnalyticsController {
  constructor(
    private analyticsService: AnalyticsService,
    private clickhouseService: ClickHouseService,
  ) {}

  @Get('kpi')
  @ApiOperation({ summary: 'Get KPI metrics for the organization' })
  @ApiQuery({ name: 'start', description: 'Start date (YYYY-MM-DD)' })
  @ApiQuery({ name: 'end', description: 'End date (YYYY-MM-DD)' })
  @ApiResponse({
    status: 200,
    description: 'KPI metrics retrieved successfully',
    type: KpiMetricsResponse,
  })
  async getKpiMetrics(
    @Request() req,
    @Query('start') start: string,
    @Query('end') end: string,
  ): Promise<KpiMetricsResponse> {
    const organizationId = req.user.organizationId;
    const dateRange = { start, end };
    
    return this.analyticsService.getKpiMetrics(organizationId, dateRange);
  }

  @Get('revenue/time-series')
  @ApiOperation({ summary: 'Get revenue time series data' })
  @ApiQuery({ name: 'start', description: 'Start date (YYYY-MM-DD)' })
  @ApiQuery({ name: 'end', description: 'End date (YYYY-MM-DD)' })
  @ApiQuery({ 
    name: 'granularity', 
    description: 'Time granularity',
    enum: ['hour', 'day', 'week', 'month'],
    required: false 
  })
  @ApiResponse({
    status: 200,
    description: 'Revenue time series data retrieved successfully',
    type: [TimeSeriesResponse],
  })
  async getRevenueTimeSeries(
    @Request() req,
    @Query('start') start: string,
    @Query('end') end: string,
    @Query('granularity') granularity: 'hour' | 'day' | 'week' | 'month' = 'day',
  ): Promise<TimeSeriesResponse[]> {
    const organizationId = req.user.organizationId;
    const dateRange = { start, end };
    
    return this.analyticsService.getRevenueTimeSeries(organizationId, dateRange, granularity);
  }

  @Get('products/performance')
  @ApiOperation({ summary: 'Get product performance data' })
  @ApiQuery({ name: 'start', description: 'Start date (YYYY-MM-DD)' })
  @ApiQuery({ name: 'end', description: 'End date (YYYY-MM-DD)' })
  @ApiQuery({ 
    name: 'limit', 
    description: 'Number of products to return',
    required: false,
    type: Number 
  })
  @ApiResponse({
    status: 200,
    description: 'Product performance data retrieved successfully',
    type: [ProductPerformanceResponse],
  })
  async getProductPerformance(
    @Request() req,
    @Query('start') start: string,
    @Query('end') end: string,
    @Query('limit', new ParseIntPipe({ optional: true })) limit: number = 50,
  ): Promise<ProductPerformanceResponse[]> {
    const organizationId = req.user.organizationId;
    const dateRange = { start, end };
    
    return this.analyticsService.getProductPerformance(organizationId, dateRange, limit);
  }

  @Get('optimization/impact')
  @ApiOperation({ summary: 'Get optimization impact analysis' })
  @ApiQuery({ name: 'start', description: 'Start date (YYYY-MM-DD)' })
  @ApiQuery({ name: 'end', description: 'End date (YYYY-MM-DD)' })
  @ApiResponse({
    status: 200,
    description: 'Optimization impact data retrieved successfully',
    type: [OptimizationImpactResponse],
  })
  async getOptimizationImpact(
    @Request() req,
    @Query('start') start: string,
    @Query('end') end: string,
  ): Promise<OptimizationImpactResponse[]> {
    const organizationId = req.user.organizationId;
    const dateRange = { start, end };
    
    return this.analyticsService.getOptimizationImpact(organizationId, dateRange);
  }

  @Get('elasticity')
  @ApiOperation({ summary: 'Get price elasticity analysis' })
  @ApiQuery({ 
    name: 'productIds', 
    description: 'Comma-separated list of product IDs',
    required: false 
  })
  @ApiResponse({
    status: 200,
    description: 'Elasticity analysis data retrieved successfully',
    type: [ElasticityAnalysisResponse],
  })
  async getElasticityAnalysis(
    @Request() req,
    @Query('productIds') productIds?: string,
  ): Promise<ElasticityAnalysisResponse[]> {
    const organizationId = req.user.organizationId;
    const productIdArray = productIds ? productIds.split(',') : undefined;
    
    return this.analyticsService.getElasticityAnalysis(organizationId, productIdArray);
  }

  @Get('products/:productId/variants/:variantId/price-history')
  @ApiOperation({ summary: 'Get price change history for a product variant' })
  @ApiParam({ name: 'productId', description: 'Product ID' })
  @ApiParam({ name: 'variantId', description: 'Variant ID' })
  @ApiQuery({ name: 'start', description: 'Start date (YYYY-MM-DD)' })
  @ApiQuery({ name: 'end', description: 'End date (YYYY-MM-DD)' })
  @ApiResponse({
    status: 200,
    description: 'Price history data retrieved successfully',
    type: [TimeSeriesResponse],
  })
  async getPriceChangeHistory(
    @Request() req,
    @Param('productId') productId: string,
    @Param('variantId') variantId: string,
    @Query('start') start: string,
    @Query('end') end: string,
  ): Promise<TimeSeriesResponse[]> {
    const organizationId = req.user.organizationId;
    const dateRange = { start, end };
    
    return this.analyticsService.getPriceChangeHistory(organizationId, productId, variantId, dateRange);
  }

  @Get('products/:productId/competitor-analysis')
  @ApiOperation({ summary: 'Get competitor price analysis for a product' })
  @ApiParam({ name: 'productId', description: 'Product ID' })
  @ApiQuery({ name: 'start', description: 'Start date (YYYY-MM-DD)' })
  @ApiQuery({ name: 'end', description: 'End date (YYYY-MM-DD)' })
  @ApiResponse({
    status: 200,
    description: 'Competitor analysis data retrieved successfully',
    type: [TimeSeriesResponse],
  })
  async getCompetitorAnalysis(
    @Request() req,
    @Param('productId') productId: string,
    @Query('start') start: string,
    @Query('end') end: string,
  ): Promise<TimeSeriesResponse[]> {
    const organizationId = req.user.organizationId;
    const dateRange = { start, end };
    
    return this.analyticsService.getCompetitorAnalysis(organizationId, productId, dateRange);
  }

  @Get('health')
  @ApiOperation({ summary: 'Check ClickHouse connection health' })
  @ApiResponse({
    status: 200,
    description: 'ClickHouse connection status',
    schema: {
      type: 'object',
      properties: {
        status: { type: 'string' },
        clickhouse: { type: 'boolean' },
      },
    },
  })
  async getHealth() {
    const clickhouseStatus = await this.clickhouseService.ping();
    
    return {
      status: 'ok',
      clickhouse: clickhouseStatus,
    };
  }
}
