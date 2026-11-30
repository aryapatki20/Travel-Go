#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# TravelGo EC2 Deployment Script
# Run this script on an Ubuntu EC2 instance (us-east-1) with IAM role
# 'custom_user_role' attached.
# ─────────────────────────────────────────────────────────────────────────────
set -e

# Step 1: Update system packages and install Python, pip, venv, and Git
sudo apt update
sudo apt install -y python3-pip python3-venv git

# Step 2: Clone the project repository
git clone https://github.com/anika-k06/Travel-Go.git
cd Travel-Go

# Step 3: Create and activate Python virtual environment
python3 -m venv venv
source venv/bin/activate

# Step 4: Install all application dependencies from requirements.txt
pip install -r requirements.txt

# Step 5: Configure production environment variables
export FLASK_APP=app.py
export FLASK_ENV=production
export AWS_REGION=us-east-1
export DYNAMODB_USERS_TABLE=travel-Users
export DYNAMODB_BOOKINGS_TABLE=Bookings
export USE_MOCK_AWS=false
# Replace <ACCOUNT_ID> with your actual AWS Account ID before running:
export SNS_TOPIC_ARN=${SNS_TOPIC_ARN:-"arn:aws:sns:us-east-1:<ACCOUNT_ID>:BookingConfirmation"}

# Step 6: Start the Flask application in production mode using Gunicorn on port 80
sudo -E venv/bin/gunicorn --workers 2 --bind 0.0.0.0:80 app:app
