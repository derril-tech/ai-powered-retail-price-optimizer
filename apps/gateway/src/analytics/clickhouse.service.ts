import { Injectable, Logger } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { ClickHouse } from 'clickhouse';

export interface ClickHouseQueryResult {
  data: any[];
  rows: number;
  statistics: {
    elapsed: number;
    rows_read: number;
    bytes_read: number;
  };
}

@Injectable()
export class ClickHouseService {
  private readonly logger = new Logger(ClickHouseService.name);
  private clickhouse: ClickHouse;

  constructor(private configService: ConfigService) {
    this.initializeClickHouse();
  }

  private initializeClickHouse() {
    const clickhouseUrl = this.configService.get<string>('CLICKHOUSE_URL');
    const clickhouseUser = this.configService.get<string>('CLICKHOUSE_USER');
    const clickhousePassword = this.configService.get<string>('CLICKHOUSE_PASSWORD');
    const clickhouseDatabase = this.configService.get<string>('CLICKHOUSE_DATABASE', 'retail_optimizer');

    this.clickhouse = new ClickHouse({
      url: clickhouseUrl,
      user: clickhouseUser,
      password: clickhousePassword,
      database: clickhouseDatabase,
      debug: false,
      basicAuth: null,
      isUseGzip: false,
      format: 'json',
      raw: false,
      config: {
        session_timeout: 60,
        output_format_json_quote_64bit_integers: 0,
      },
    });
  }

  async query<T = any>(sql: string, params?: Record<string, any>): Promise<ClickHouseQueryResult> {
    try {
      this.logger.debug(`Executing ClickHouse query: ${sql}`);
      
      const result = await this.clickhouse.query(sql, {
        params,
        format: 'JSONEachRow',
      });

      const data = await result.json();
      const statistics = result.statistics || { elapsed: 0, rows_read: 0, bytes_read: 0 };

      return {
        data,
        rows: data.length,
        statistics,
      };
    } catch (error) {
      this.logger.error(`ClickHouse query failed: ${error.message}`, error.stack);
      throw new Error(`ClickHouse query failed: ${error.message}`);
    }
  }

  async insert(table: string, data: any[]): Promise<void> {
    try {
      this.logger.debug(`Inserting ${data.length} rows into ${table}`);
      
      await this.clickhouse.insert(table, data);
    } catch (error) {
      this.logger.error(`ClickHouse insert failed: ${error.message}`, error.stack);
      throw new Error(`ClickHouse insert failed: ${error.message}`);
    }
  }

  async ping(): Promise<boolean> {
    try {
      await this.clickhouse.query('SELECT 1');
      return true;
    } catch (error) {
      this.logger.error(`ClickHouse ping failed: ${error.message}`);
      return false;
    }
  }
}
