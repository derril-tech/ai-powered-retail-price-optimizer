import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { User } from '../entities/user.entity';
import { Membership } from '../entities/membership.entity';
import { UsersService } from './users.service';

@Module({
  imports: [TypeOrmModule.forFeature([User, Membership])],
  providers: [UsersService],
  exports: [UsersService],
})
export class UsersModule {}
