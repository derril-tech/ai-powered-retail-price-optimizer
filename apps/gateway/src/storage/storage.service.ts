import { Injectable } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { S3Client, PutObjectCommand, GetObjectCommand, DeleteObjectCommand } from '@aws-sdk/client-s3';
import { getSignedUrl } from '@aws-sdk/s3-request-presigner';

@Injectable()
export class StorageService {
  private s3Client: S3Client;
  private bucket: string;

  constructor(private configService: ConfigService) {
    this.s3Client = new S3Client({
      region: this.configService.get('AWS_REGION', 'us-east-1'),
      endpoint: this.configService.get('MINIO_ENDPOINT'),
      credentials: {
        accessKeyId: this.configService.get('MINIO_ACCESS_KEY') || this.configService.get('AWS_ACCESS_KEY_ID'),
        secretAccessKey: this.configService.get('MINIO_SECRET_KEY') || this.configService.get('AWS_SECRET_ACCESS_KEY'),
      },
      forcePathStyle: !!this.configService.get('MINIO_ENDPOINT'), // Required for MinIO
    });
    this.bucket = this.configService.get('MINIO_BUCKET') || this.configService.get('AWS_S3_BUCKET');
  }

  async uploadFile(key: string, data: Buffer, contentType?: string): Promise<string> {
    const command = new PutObjectCommand({
      Bucket: this.bucket,
      Key: key,
      Body: data,
      ContentType: contentType,
    });

    await this.s3Client.send(command);
    return `s3://${this.bucket}/${key}`;
  }

  async getFile(key: string): Promise<Buffer> {
    const command = new GetObjectCommand({
      Bucket: this.bucket,
      Key: key,
    });

    const response = await this.s3Client.send(command);
    return Buffer.from(await response.Body.transformToByteArray());
  }

  async deleteFile(key: string): Promise<void> {
    const command = new DeleteObjectCommand({
      Bucket: this.bucket,
      Key: key,
    });

    await this.s3Client.send(command);
  }

  async getSignedUrl(key: string, operation: 'get' | 'put' = 'get', expiresIn = 3600): Promise<string> {
    const command = operation === 'get' 
      ? new GetObjectCommand({ Bucket: this.bucket, Key: key })
      : new PutObjectCommand({ Bucket: this.bucket, Key: key });

    return getSignedUrl(this.s3Client, command, { expiresIn });
  }
}
