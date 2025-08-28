import { Entity, PrimaryGeneratedColumn, Column, CreateDateColumn, UpdateDateColumn, ManyToOne, JoinColumn } from 'typeorm';

@Entity('elasticities', { schema: 'modeling' })
export class Elasticity {
  @PrimaryGeneratedColumn('uuid')
  id: string;

  @Column({ type: 'uuid' })
  organizationId: string;

  @Column({ type: 'uuid' })
  variantId: string;

  @Column({ type: 'decimal', precision: 8, scale: 4, nullable: true })
  ownElasticity: number;

  @Column({ type: 'jsonb', default: {} })
  crossElasticities: Record<string, any>;

  @Column({ type: 'jsonb', default: {} })
  confidenceInterval: Record<string, any>;

  @Column({ type: 'varchar', length: 50, nullable: true })
  modelVersion: string;

  @Column({ type: 'jsonb', default: {} })
  trainingDataRange: Record<string, any>;

  @Column({ type: 'jsonb', default: {} })
  metrics: Record<string, any>;

  @CreateDateColumn({ type: 'timestamp with time zone' })
  createdAt: Date;

  @UpdateDateColumn({ type: 'timestamp with time zone' })
  updatedAt: Date;

  @ManyToOne(() => Organization)
  @JoinColumn({ name: 'organizationId' })
  organization: Organization;

  @ManyToOne(() => Variant)
  @JoinColumn({ name: 'variantId' })
  variant: Variant;
}
