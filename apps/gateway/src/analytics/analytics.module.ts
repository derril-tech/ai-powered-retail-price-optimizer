import { Module } from '@nestjs/common';
import { ConfigModule } from '@nestjs/config';
import { AnalyticsController } from './analytics.controller';
import { AnalyticsService } from './analytics.service';
import { ClickHouseService } from './clickhouse.service';

@Module({
  imports: [ConfigModule],
  controllers: [AnalyticsController],
  providers: [AnalyticsService, ClickHouseService],
  exports: [AnalyticsService, ClickHouseService],
})
export class AnalyticsModule {}
