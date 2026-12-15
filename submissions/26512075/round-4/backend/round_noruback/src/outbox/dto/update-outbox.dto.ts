import { PartialType } from '@nestjs/mapped-types';
import { CreateOutboxDto } from './create-outbox.dto.js';

export class UpdateOutboxDto extends PartialType(CreateOutboxDto) {}
