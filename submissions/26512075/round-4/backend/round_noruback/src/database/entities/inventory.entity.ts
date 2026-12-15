import { Column, Entity, PrimaryColumn } from 'typeorm';




@Entity({ name: 'inventory' })
export class Inventory {
    @PrimaryColumn({ type: 'text' })
    sku!: string;

    @Column({ name: 'unit_cost', type: 'bigint' })
    unitCost!: string;

    @Column({ type: 'integer' })
    stock!: number;

    @Column({ name: 'ask_unit_price', type: 'bigint' })
    askUnitPrice!: string;
}



