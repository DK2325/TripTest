-- One database per service: each service owns its data and only talks to the others over HTTP.
CREATE DATABASE IF NOT EXISTS booking_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS wallet_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS supplier_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

GRANT ALL PRIVILEGES ON booking_db.* TO 'travel'@'%';
GRANT ALL PRIVILEGES ON wallet_db.* TO 'travel'@'%';
GRANT ALL PRIVILEGES ON supplier_db.* TO 'travel'@'%';
FLUSH PRIVILEGES;
