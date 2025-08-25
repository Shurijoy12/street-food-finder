CREATE DATABASE IF NOT EXISTS streetfood CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE streetfood;

CREATE TABLE IF NOT EXISTS vendors (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  food_type VARCHAR(100),
  dietary_tags SET('vegan','halal','gluten-free'),
  latitude DECIMAL(10,8) NOT NULL,
  longitude DECIMAL(11,8) NOT NULL,
  is_truck TINYINT(1) DEFAULT 0,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ratings (
  id INT AUTO_INCREMENT PRIMARY KEY,
  vendor_id INT NOT NULL,
  rating INT NOT NULL CHECK (rating BETWEEN 1 AND 5),
  comment TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (vendor_id) REFERENCES vendors(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Latest truck location per vendor (append-only, latest row is used)
CREATE TABLE IF NOT EXISTS truck_locations (
  id INT AUTO_INCREMENT PRIMARY KEY,
  vendor_id INT NOT NULL,
  latitude DECIMAL(10,8) NOT NULL,
  longitude DECIMAL(11,8) NOT NULL,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (vendor_id) REFERENCES vendors(id) ON DELETE CASCADE,
  INDEX (vendor_id, updated_at)
) ENGINE=InnoDB;

-- Demo seed (optional)
INSERT INTO vendors(name, food_type, dietary_tags, latitude, longitude, is_truck)
VALUES
('Tasty Tacos','Mexican','halal',40.7138,-74.0030,0),
('Vegan Delights','Vegan','vegan,gluten-free',40.7112,-74.0100,0),
('Rolling Noodles','Asian','',40.7165,-74.0052,1);

INSERT INTO ratings(vendor_id, rating, comment) VALUES
(1,5,'Amazing tacos!'),
(1,4,'Good value.'),
(2,5,'Great vegan bowls.');

INSERT INTO truck_locations(vendor_id, latitude, longitude) VALUES
(3,40.7165,-74.0052);
