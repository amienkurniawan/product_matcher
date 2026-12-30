-- Schema Product Matcher (idempotent: aman untuk init baru maupun migrasi volume existing)

CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TABLE IF NOT EXISTS companies (
    id SERIAL PRIMARY KEY,
    company_name VARCHAR(255) NOT NULL UNIQUE,
    source VARCHAR(50) DEFAULT 'internal',
    external_vendor_id VARCHAR(100),
    address TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    parent_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    category_name VARCHAR(255) NOT NULL,
    normalized_name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS product_units (
    id SERIAL PRIMARY KEY,
    unit_name VARCHAR(50) NOT NULL UNIQUE,
    normalized_unit VARCHAR(50) NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id BIGSERIAL PRIMARY KEY,
    company_id INTEGER REFERENCES companies(id) ON DELETE RESTRICT,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    product_unit_id INTEGER REFERENCES product_units(id) ON DELETE SET NULL,
    product_name VARCHAR(255) NOT NULL,
    variant_name VARCHAR(255),
    sku_or_part_number VARCHAR(100),
    brand VARCHAR(100),
    description TEXT,
    clean_description TEXT,
    price DECIMAL(15, 2) NOT NULL CHECK (price >= 0),
    product_url TEXT,
    source_type VARCHAR(30) NOT NULL,
    external_product_id VARCHAR(100),
    jenis_transaksi VARCHAR(30) NOT NULL DEFAULT 'BARANG',
    skala VARCHAR(30),
    konsep_fungsi TEXT[],
    functional_profile JSONB,
    metadata_extra JSONB,
    qdrant_point_id VARCHAR(64),
    embedding_status VARCHAR(20) NOT NULL DEFAULT 'pending',
    embedded_at TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_products_source_external_id UNIQUE (source_type, external_product_id)
);

-- Migrasi kolom/constraint tambahan jika tabel products sudah ada dari schema lama
ALTER TABLE products ALTER COLUMN source_type TYPE VARCHAR(30);
ALTER TABLE products ADD COLUMN IF NOT EXISTS clean_description TEXT;
ALTER TABLE products ADD COLUMN IF NOT EXISTS jenis_transaksi VARCHAR(30) NOT NULL DEFAULT 'BARANG';
ALTER TABLE products ADD COLUMN IF NOT EXISTS skala VARCHAR(30);
ALTER TABLE products ADD COLUMN IF NOT EXISTS konsep_fungsi TEXT[];
ALTER TABLE products ADD COLUMN IF NOT EXISTS functional_profile JSONB;
ALTER TABLE products ADD COLUMN IF NOT EXISTS metadata_extra JSONB;
ALTER TABLE products ADD COLUMN IF NOT EXISTS qdrant_point_id VARCHAR(64);
ALTER TABLE products ADD COLUMN IF NOT EXISTS embedding_status VARCHAR(20) NOT NULL DEFAULT 'pending';
ALTER TABLE products ADD COLUMN IF NOT EXISTS embedded_at TIMESTAMP;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'uq_products_source_external_id' AND conrelid = 'products'::regclass
    ) THEN
        ALTER TABLE products
            ADD CONSTRAINT uq_products_source_external_id UNIQUE (source_type, external_product_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_products_price_non_negative' AND conrelid = 'products'::regclass
    ) THEN
        ALTER TABLE products
            ADD CONSTRAINT chk_products_price_non_negative CHECK (price >= 0);
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS product_images (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT REFERENCES products(id) ON DELETE CASCADE,
    image_url TEXT NOT NULL,
    local_storage_path TEXT,
    is_primary BOOLEAN DEFAULT TRUE,
    image_hash VARCHAR(64),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS product_matches (
    id BIGSERIAL PRIMARY KEY,
    internal_product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    external_product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    rank_position INTEGER,
    text_score DECIMAL(5, 4),
    image_score DECIMAL(5, 4),
    function_score DECIMAL(5, 4),
    spec_score DECIMAL(5, 4),
    bm25_score DECIMAL(5, 4),
    penalty DECIMAL(5, 4),
    combined_score DECIMAL(5, 4),
    price_ratio DECIMAL(12, 4),
    price_flag VARCHAR(40),
    match_method VARCHAR(50) NOT NULL DEFAULT 'hybrid',
    match_grade VARCHAR(40),
    match_reason TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_product_matches_distinct CHECK (internal_product_id <> external_product_id),
    CONSTRAINT uq_product_matches_pair UNIQUE (internal_product_id, external_product_id)
);

-- Indexes untuk pencarian, filter, & join
CREATE INDEX IF NOT EXISTS idx_categories_parent_id ON categories(parent_id);
CREATE INDEX IF NOT EXISTS idx_categories_normalized_name ON categories(normalized_name);

CREATE INDEX IF NOT EXISTS idx_products_company_id ON products(company_id);
CREATE INDEX IF NOT EXISTS idx_products_category_id ON products(category_id);
CREATE INDEX IF NOT EXISTS idx_products_product_unit_id ON products(product_unit_id);
CREATE INDEX IF NOT EXISTS idx_products_sku ON products(sku_or_part_number);
CREATE INDEX IF NOT EXISTS idx_products_brand ON products(brand);
CREATE INDEX IF NOT EXISTS idx_products_source_type ON products(source_type);
CREATE INDEX IF NOT EXISTS idx_products_jenis_transaksi ON products(jenis_transaksi);
CREATE INDEX IF NOT EXISTS idx_products_skala ON products(skala);
CREATE INDEX IF NOT EXISTS idx_products_embedding_status ON products(embedding_status);
CREATE INDEX IF NOT EXISTS idx_products_konsep_fungsi ON products USING GIN (konsep_fungsi);
CREATE INDEX IF NOT EXISTS idx_products_functional_profile ON products USING GIN (functional_profile);

CREATE INDEX IF NOT EXISTS idx_product_images_product_id ON product_images(product_id);
CREATE INDEX IF NOT EXISTS idx_product_images_image_hash ON product_images(image_hash);

CREATE INDEX IF NOT EXISTS idx_product_matches_internal_id ON product_matches(internal_product_id);
CREATE INDEX IF NOT EXISTS idx_product_matches_external_id ON product_matches(external_product_id);
CREATE INDEX IF NOT EXISTS idx_product_matches_status ON product_matches(status);
CREATE INDEX IF NOT EXISTS idx_product_matches_grade ON product_matches(match_grade);
CREATE INDEX IF NOT EXISTS idx_product_matches_price_flag ON product_matches(price_flag);

-- Trigger auto-update updated_at
DROP TRIGGER IF EXISTS trg_companies_updated_at ON companies;
CREATE TRIGGER trg_companies_updated_at
    BEFORE UPDATE ON companies
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS trg_products_updated_at ON products;
CREATE TRIGGER trg_products_updated_at
    BEFORE UPDATE ON products
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS trg_product_matches_updated_at ON product_matches;
CREATE TRIGGER trg_product_matches_updated_at
    BEFORE UPDATE ON product_matches
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
