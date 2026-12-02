-- 009_user_identities_single.sql（M2c M2C-04）：單一綁定政策。
-- 每個 REACH user 最多綁定一個 Google (iss, sub)；首次 linking 併發由 user row lock 串列化，
-- 此唯一約束為第二道防線（並行下第二筆 INSERT 衝突 → 回 403）。
ALTER TABLE user_identities ADD CONSTRAINT user_identities_user_id_key UNIQUE (user_id);
