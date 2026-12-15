import { PartialType } from '@nestjs/mapped-types';
import { CreateCacheDto } from './create-cache.dto.js';

export class UpdateCacheDto extends PartialType(CreateCacheDto) {}
