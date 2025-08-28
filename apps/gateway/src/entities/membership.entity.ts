import {
  Entity,
  PrimaryGeneratedColumn,
  Column,
  CreateDateColumn,
  ManyToOne,
  JoinColumn,
} from 'typeorm';
import { ApiProperty } from '@nestjs/swagger';

import { User } from './user.entity';
import { Organization } from './organization.entity';

@Entity('memberships', { schema: 'auth' })
export class Membership {
  @ApiProperty({
    description: 'Membership ID',
    example: '123e4567-e89b-12d3-a456-426614174000',
  })
  @PrimaryGeneratedColumn('uuid')
  id: string;

  @ApiProperty({
    description: 'User ID',
    example: '123e4567-e89b-12d3-a456-426614174000',
  })
  @Column({ type: 'uuid' })
  userId: string;

  @ApiProperty({
    description: 'Organization ID',
    example: '123e4567-e89b-12d3-a456-426614174000',
  })
  @Column({ type: 'uuid' })
  organizationId: string;

  @ApiProperty({
    description: 'User role in organization',
    example: 'admin',
  })
  @Column({ type: 'varchar', length: 50, default: 'member' })
  role: string;

  @ApiProperty({
    description: 'User permissions',
    example: ['read:all', 'write:all'],
  })
  @Column({ type: 'jsonb', default: [] })
  permissions: string[];

  @ApiProperty({
    description: 'Membership creation date',
    example: '2023-01-01T00:00:00.000Z',
  })
  @CreateDateColumn({ type: 'timestamp with time zone' })
  createdAt: Date;

  // Relations
  @ManyToOne(() => User, (user) => user.memberships)
  @JoinColumn({ name: 'userId' })
  user: User;

  @ManyToOne(() => Organization, (organization) => organization.memberships)
  @JoinColumn({ name: 'organizationId' })
  organization: Organization;
}
