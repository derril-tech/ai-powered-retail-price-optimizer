import { NestFactory } from '@nestjs/core';
import { ValidationPipe } from '@nestjs/common';
import { SwaggerModule, DocumentBuilder } from '@nestjs/swagger';
import { AppModule } from './app.module';
import { ConfigService } from '@nestjs/config';
import helmet from 'helmet';
import compression from 'compression';
import * as compression from 'compression';

async function bootstrap() {
  const app = await NestFactory.create(AppModule);
  const configService = app.get(ConfigService);

  // Security middleware
  app.use(helmet());
  app.use(compression());

  // CORS
  app.enableCors({
    origin: configService.get('CORS_ORIGIN', 'http://localhost:3000'),
    credentials: true,
  });

  // Global prefix
  app.setGlobalPrefix(configService.get('API_PREFIX', '/v1'));

  // Validation pipe
  app.useGlobalPipes(
    new ValidationPipe({
      whitelist: true,
      forbidNonWhitelisted: true,
      transform: true,
      transformOptions: {
        enableImplicitConversion: true,
      },
    }),
  );

  // OpenAPI 3.1 documentation
  const config = new DocumentBuilder()
    .setTitle('Retail Price Optimizer API')
    .setDescription(
      'AI-powered retail price optimization platform with elasticity modeling, demand forecasting, and automated pricing recommendations.',
    )
    .setVersion('1.0.0')
    .addBearerAuth()
    .addTag('auth', 'Authentication and authorization')
    .addTag('connectors', 'E-commerce platform integrations')
    .addTag('imports', 'Data import operations')
    .addTag('modeling', 'ML model training and management')
    .addTag('optimization', 'Price optimization and recommendations')
    .addTag('approvals', 'Recommendation approval workflow')
    .addTag('publishing', 'Price publishing to e-commerce platforms')
    .addTag('analytics', 'Business intelligence and reporting')
    .addTag('experiments', 'A/B testing and experimentation')
    .build();

  const document = SwaggerModule.createDocument(app, config, {
    extraModels: [],
  });

  SwaggerModule.setup('docs', app, document, {
    swaggerOptions: {
      persistAuthorization: true,
    },
  });

  // Problem+JSON error responses
  app.use((req, res, next) => {
    res.setHeader('Content-Type', 'application/problem+json');
    next();
  });

  const port = configService.get('API_PORT', 3001);
  await app.listen(port);

  console.log(`🚀 Application is running on: http://localhost:${port}`);
  console.log(`📚 API Documentation: http://localhost:${port}/docs`);
}

bootstrap();
