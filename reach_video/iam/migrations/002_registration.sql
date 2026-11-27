-- 自助註冊：新帳號為 pending，須由 Owner/Admin 核准後才能登入。
ALTER TABLE users DROP CONSTRAINT users_status_check;
ALTER TABLE users ADD CONSTRAINT users_status_check CHECK (status IN ('active', 'disabled', 'pending'));
