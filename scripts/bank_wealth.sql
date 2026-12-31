/*
 Navicat Premium Data Transfer

 Source Server         : localhost
 Source Server Type    : MySQL
 Source Server Version : 80025
 Source Host           : localhost:3306
 Source Schema         : bank_wealth

 Target Server Type    : MySQL
 Target Server Version : 80025
 File Encoding         : 65001

 Date: 29/12/2026 16:54:36
*/

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- ----------------------------
-- Table structure for app_user
-- ----------------------------
DROP TABLE IF EXISTS `app_user`;
CREATE TABLE `app_user`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT,
  `username` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '登录名',
  `password_hash` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT 'scrypt 哈希',
  `display_name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '展示名',
  `is_active` tinyint(1) NOT NULL DEFAULT 1 COMMENT '停用后不可登录',
  `last_login_at` datetime(0) DEFAULT NULL,
  `created_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0),
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_app_user_username`(`username`) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '登录用户' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for crawl_snapshot
-- ----------------------------
DROP TABLE IF EXISTS `crawl_snapshot`;
CREATE TABLE `crawl_snapshot`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT,
  `product_reg_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL,
  `source_url` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `snapshot_json` json NOT NULL,
  `fetched_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `task_id` bigint(0) DEFAULT NULL COMMENT '产生该快照的 crawl_task.id',
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `idx_snapshot_reg`(`product_reg_code`) USING BTREE,
  INDEX `idx_snapshot_task`(`task_id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 1 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '抓取原始快照' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for crawl_task
-- ----------------------------
DROP TABLE IF EXISTS `crawl_task`;
CREATE TABLE `crawl_task`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT,
  `task_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT 'LIST_DETAIL/FULL/INCREMENT',
  `issuer` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL,
  `params_json` json,
  `status` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'PENDING',
  `started_at` datetime(0) DEFAULT NULL,
  `finished_at` datetime(0) DEFAULT NULL,
  `total_count` int(0) DEFAULT 0,
  `success_count` int(0) DEFAULT 0,
  `fail_count` int(0) DEFAULT 0,
  `error_msg` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci,
  `created_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `scheduled_job_id` bigint(0) DEFAULT NULL COMMENT '来源定时任务 id；手动触发为空',
  PRIMARY KEY (`id`) USING BTREE,
  INDEX `ix_crawl_task_scheduled_job_id`(`scheduled_job_id`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 2 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '爬虫任务' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for scheduled_job
-- ----------------------------
DROP TABLE IF EXISTS `scheduled_job`;
CREATE TABLE `scheduled_job`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT,
  `name` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '任务名称',
  `task_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '抓取类型',
  `issuer` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '发行机构；SWEEP 为空',
  `filters_json` json COMMENT '抓取过滤条件',
  `cron_hours` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '每天触发的整点，如 2,14',
  `interval_hours` int(0) NOT NULL DEFAULT 12,
  `enabled` tinyint(1) NOT NULL DEFAULT 1 COMMENT '停用后不调度',
  `last_task_id` bigint(0) DEFAULT NULL COMMENT '最近一次执行产生的任务 id',
  `last_run_at` datetime(0) DEFAULT NULL COMMENT '最近一次触发时间',
  `created_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0),
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_scheduled_job_name`(`name`) USING BTREE
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '定时任务' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for issuer
-- ----------------------------
DROP TABLE IF EXISTS `issuer`;
CREATE TABLE `issuer`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT,
  `name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '发行机构全称',
  `created_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0),
  `platform_name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '平台实际披露主体全称',
  `verify_status` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'UNVERIFIED',
  `verified_at` datetime(0) DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT 1,
  `last_crawled_at` datetime(0) DEFAULT NULL,
  `note` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci,
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_issuer_name`(`name`) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 2 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '发行机构' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for product
-- ----------------------------
DROP TABLE IF EXISTS `product`;
CREATE TABLE `product`  (
  `product_reg_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '产品登记编码',
  `product_name` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `product_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '产品代码',
  `issuer` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '发行机构',
  `risk_level` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '风险等级，如R2',
  `investment_type` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '投资性质',
  `operation_mode` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '运作模式',
  `term_type` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '期限类型',
  `status` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci DEFAULT NULL COMMENT '产品状态',
  `start_date` date DEFAULT NULL COMMENT '起始日期/成立日',
  `end_date` date DEFAULT NULL COMMENT '结束日期/终止日',
  `source_url` varchar(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `raw_json` json,
  `first_seen_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `last_fetched_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `issuer_id` bigint(0) DEFAULT NULL COMMENT '所属发行机构',
  PRIMARY KEY (`product_reg_code`) USING BTREE,
  INDEX `idx_issuer`(`issuer`) USING BTREE,
  INDEX `idx_risk`(`risk_level`) USING BTREE,
  INDEX `idx_inv_type`(`investment_type`) USING BTREE,
  INDEX `idx_status`(`status`) USING BTREE,
  INDEX `idx_issuer_id`(`issuer_id`) USING BTREE,
  CONSTRAINT `fk_product_issuer` FOREIGN KEY (`issuer_id`) REFERENCES `issuer` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE = InnoDB CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '银行理财产品（产品级）' ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for product_share
-- ----------------------------
DROP TABLE IF EXISTS `product_share`;
CREATE TABLE `product_share`  (
  `id` bigint(0) NOT NULL AUTO_INCREMENT,
  `product_reg_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `share_code` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '份额代码',
  `benchmark_text` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '业绩比较基准原文',
  `benchmark_low` decimal(10, 4) DEFAULT NULL,
  `benchmark_high` decimal(10, 4) DEFAULT NULL,
  `benchmark_mid` decimal(10, 4) DEFAULT NULL COMMENT '(low+high)/2，用于排序',
  `benchmark_reason` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci COMMENT '测算依据',
  `created_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime(0) NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP(0),
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_product_share`(`product_reg_code`, `share_code`) USING BTREE,
  INDEX `idx_benchmark_mid`(`benchmark_mid`) USING BTREE,
  CONSTRAINT `product_share_ibfk_1` FOREIGN KEY (`product_reg_code`) REFERENCES `product` (`product_reg_code`) ON DELETE CASCADE ON UPDATE RESTRICT
) ENGINE = InnoDB AUTO_INCREMENT = 1 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci COMMENT = '产品份额与业绩比较基准' ROW_FORMAT = Dynamic;

SET FOREIGN_KEY_CHECKS = 1;
