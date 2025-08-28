import { Module } from '@nestjs/common';
import { ConfigModule } from '@nestjs/config';
import { TypeOrmModule } from '@nestjs/typeorm';
import { ThrottlerModule } from '@nestjs/throttler';
import { ScheduleModule } from '@nestjs/schedule';

// Core modules
import { AuthModule } from './auth/auth.module';
import { ConnectorsModule } from './connectors/connectors.module';
import { ImportsModule } from './imports/imports.module';
import { ModelingModule } from './modeling/modeling.module';
import { OptimizationModule } from './optimization/optimization.module';
import { ApprovalsModule } from './approvals/approvals.module';
import { PublishingModule } from './publishing/publishing.module';
import { AnalyticsModule } from './analytics/analytics.module';
import { ExperimentsModule } from './experiments/experiments.module';

// Shared modules
import { DatabaseModule } from './database/database.module';
import { CacheModule } from './cache/cache.module';
import { MessagingModule } from './messaging/messaging.module';
import { StorageModule } from './storage/storage.module';

@Module({
  imports: [
    // Configuration
    ConfigModule.forRoot({
      isGlobal: true,
      envFilePath: ['.env.local', '.env'],
    }),

    // Rate limiting
    ThrottlerModule.forRoot([
      {
        ttl: 60000, // 1 minute
        limit: 100, // 100 requests per minute
      },
    ]),

    // Scheduling
    ScheduleModule.forRoot(),

    // Database and infrastructure
    DatabaseModule,
    CacheModule,
    MessagingModule,
    StorageModule,

    // Feature modules
    AuthModule,
    ConnectorsModule,
    ImportsModule,
    ModelingModule,
    OptimizationModule,
    ApprovalsModule,
    PublishingModule,
    AnalyticsModule,
    ExperimentsModule,
  ],
})
export class AppModule {}
