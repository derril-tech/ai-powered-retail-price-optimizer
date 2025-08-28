import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { ConfigModule, ConfigService } from '@nestjs/config';

// Entities
import { Organization } from '../entities/organization.entity';
import { User } from '../entities/user.entity';
import { Membership } from '../entities/membership.entity';
import { Product } from '../entities/product.entity';
import { Variant } from '../entities/variant.entity';
import { Channel } from '../entities/channel.entity';
import { Price } from '../entities/price.entity';
import { Inventory } from '../entities/inventory.entity';
import { Order } from '../entities/order.entity';
import { Competitor } from '../entities/competitor.entity';
import { Elasticity } from '../entities/elasticity.entity';
import { DemandModel } from '../entities/demand-model.entity';
import { Constraint } from '../entities/constraint.entity';
import { Recommendation } from '../entities/recommendation.entity';
import { Approval } from '../entities/approval.entity';
import { Publish } from '../entities/publish.entity';
import { Experiment } from '../entities/experiment.entity';
import { AuditLog } from '../entities/audit-log.entity';

@Module({
  imports: [
    TypeOrmModule.forRootAsync({
      imports: [ConfigModule],
      useFactory: (configService: ConfigService) => ({
        type: 'postgres',
        url: configService.get('DATABASE_URL'),
        entities: [
          Organization,
          User,
          Membership,
          Product,
          Variant,
          Channel,
          Price,
          Inventory,
          Order,
          Competitor,
          Elasticity,
          DemandModel,
          Constraint,
          Recommendation,
          Approval,
          Publish,
          Experiment,
          AuditLog,
        ],
        synchronize: configService.get('NODE_ENV') === 'development',
        logging: configService.get('NODE_ENV') === 'development',
        ssl: configService.get('NODE_ENV') === 'production' ? { rejectUnauthorized: false } : false,
      }),
      inject: [ConfigService],
    }),
  ],
})
export class DatabaseModule {}
