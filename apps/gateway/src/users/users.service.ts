import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { User } from '../entities/user.entity';
import { Membership } from '../entities/membership.entity';

@Injectable()
export class UsersService {
  constructor(
    @InjectRepository(User)
    private usersRepository: Repository<User>,
    @InjectRepository(Membership)
    private membershipsRepository: Repository<Membership>,
  ) {}

  async findByEmail(email: string): Promise<User | null> {
    return this.usersRepository.findOne({ where: { email } });
  }

  async findById(id: string): Promise<User | null> {
    return this.usersRepository.findOne({ where: { id } });
  }

  async create(userData: Partial<User>): Promise<User> {
    const user = this.usersRepository.create(userData);
    return this.usersRepository.save(user);
  }

  async createMembership(
    userId: string,
    organizationId: string,
    role: string,
    permissions: string[],
  ): Promise<Membership> {
    const membership = this.membershipsRepository.create({
      userId,
      organizationId,
      role,
      permissions,
    });
    return this.membershipsRepository.save(membership);
  }

  async getUserMemberships(userId: string): Promise<Membership[]> {
    return this.membershipsRepository.find({
      where: { userId },
      relations: ['organization'],
    });
  }
}
