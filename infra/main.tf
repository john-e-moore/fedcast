terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}
provider "aws" {
  region              = "us-east-2"
  allowed_account_ids = ["780047372408"]
}
locals {
  bucket = "fedcast-archive-780047372408-us-east-2"
  arn    = "arn:aws:s3:::${local.bucket}"
  issuer = "token.actions.githubusercontent.com"
}
resource "aws_s3_bucket" "archive" {
  bucket = local.bucket
  lifecycle { prevent_destroy = true }
}
resource "aws_s3_bucket_public_access_block" "archive" {
  bucket                  = aws_s3_bucket.archive.id
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_versioning" "archive" {
  bucket = aws_s3_bucket.archive.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "archive" {
  bucket = aws_s3_bucket.archive.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
resource "aws_s3_bucket_lifecycle_configuration" "archive" {
  bucket = aws_s3_bucket_versioning.archive.bucket
  rule {
    id     = "old-pointer-versions"
    status = "Enabled"
    filter { prefix = "metadata/current.json" }
    noncurrent_version_expiration { noncurrent_days = 90 }
  }
}
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://${local.issuer}"
  client_id_list = ["sts.amazonaws.com"]
}
resource "aws_iam_role" "collector" {
  name = "FedcastCollector"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = { StringEquals = {
        "${local.issuer}:aud" = "sts.amazonaws.com"
        "${local.issuer}:sub" = "repo:john-e-moore@132523059/fedcast@1499425282:ref:refs/heads/main"
      } }
    }]
  })
}
resource "aws_iam_role_policy" "collector" {
  name = "FedcastArchive"
  role = aws_iam_role.collector.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:GetObjectVersion", "s3:PutObject"]
      Resource = [for path in ["raw/fred/*", "normalized/fred/*", "metadata/runs/*", "metadata/current.json"] : "${local.arn}/${path}"]
    }]
  })
}
resource "aws_iam_role" "deployment" {
  name = "FedcastDeployment"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = "arn:aws:iam::780047372408:root" }
      Action    = "sts:AssumeRole"
    }]
  })
}
resource "aws_iam_role_policy" "deployment" {
  role = aws_iam_role.deployment.name
  name = "ManageFedcast"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Resource = local.arn
        Action   = ["s3:GetBucket*", "s3:GetEncryptionConfiguration", "s3:GetLifecycleConfiguration", "s3:GetReplicationConfiguration", "s3:GetAccelerateConfiguration", "s3:GetObjectLockConfiguration", "s3:ListBucket", "s3:PutBucketVersioning", "s3:PutBucketPublicAccessBlock", "s3:PutEncryptionConfiguration", "s3:PutLifecycleConfiguration", "s3:PutBucketTagging"]
      },
      {
        Effect   = "Allow"
        Resource = [aws_iam_role.deployment.arn, aws_iam_role.collector.arn]
        Action   = ["iam:GetRole", "iam:GetRolePolicy", "iam:ListRolePolicies", "iam:ListAttachedRolePolicies"]
      },
      {
        Effect   = "Allow"
        Resource = aws_iam_role.collector.arn
        Action   = ["iam:UpdateAssumeRolePolicy"]
      },
      {
        Effect   = "Allow"
        Resource = aws_iam_openid_connect_provider.github.arn
        Action   = ["iam:GetOpenIDConnectProvider", "iam:ListOpenIDConnectProviderTags"]
      }
    ]
  })
}
