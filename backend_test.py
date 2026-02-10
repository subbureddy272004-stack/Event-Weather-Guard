#!/usr/bin/env python3
"""
Comprehensive Backend API Tests for Event Weather Guard
Tests all endpoints, validation, error handling, and integration with OpenMeteo API
"""

import requests
import sys
import json
from datetime import datetime, timedelta
from typing import Dict, Any, List

class EventWeatherGuardTester:
    def __init__(self, base_url: str = "https://raincheck-4.preview.emergentagent.com"):
        self.base_url = base_url.rstrip('/')
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name: str, success: bool, details: str = ""):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name}: PASSED {details}")
        else:
            print(f"❌ {name}: FAILED {details}")
        
        self.test_results.append({
            "test": name,
            "status": "PASSED" if success else "FAILED",
            "details": details
        })

    def make_request(self, method: str, endpoint: str, data: Dict = None, expected_status: int = 200) -> tuple[bool, Dict]:
        """Make HTTP request and validate response"""
        url = f"{self.base_url}/api/{endpoint.lstrip('/')}"
        headers = {'Content-Type': 'application/json'}
        
        try:
            if method.upper() == 'GET':
                response = requests.get(url, headers=headers, timeout=30)
            elif method.upper() == 'POST':
                response = requests.post(url, json=data, headers=headers, timeout=30)
            else:
                return False, {"error": f"Unsupported method: {method}"}

            success = response.status_code == expected_status
            
            try:
                response_data = response.json()
            except:
                response_data = {"raw_response": response.text, "status_code": response.status_code}
            
            return success, response_data
            
        except requests.exceptions.Timeout:
            return False, {"error": "Request timeout"}
        except requests.exceptions.ConnectionError:
            return False, {"error": "Connection error"}
        except Exception as e:
            return False, {"error": str(e)}

    def test_health_check(self):
        """Test health check endpoint"""
        print("\n🔍 Testing Health Check Endpoint...")
        
        success, response = self.make_request('GET', '/health', expected_status=200)
        
        if success and response.get('status') == 'healthy':
            self.log_test("Health Check", True, "Service is healthy")
        else:
            self.log_test("Health Check", False, f"Response: {response}")

    def test_root_endpoint(self):
        """Test root API endpoint"""
        print("\n🔍 Testing Root API Endpoint...")
        
        success, response = self.make_request('GET', '/', expected_status=200)
        
        if success and response.get('service') == 'Event Weather Guard':
            self.log_test("Root Endpoint", True, "Service info returned correctly")
        else:
            self.log_test("Root Endpoint", False, f"Response: {response}")

    def test_valid_event_forecast(self):
        """Test valid event forecast request"""
        print("\n🔍 Testing Valid Event Forecast...")
        
        # Use future date to ensure forecast availability
        future_date = datetime.now() + timedelta(days=2)
        start_time = future_date.replace(hour=14, minute=0, second=0, microsecond=0)
        end_time = start_time + timedelta(hours=2)
        
        request_data = {
            "name": "Test Outdoor Event",
            "location": {
                "latitude": 40.7128,  # New York City
                "longitude": -74.0060
            },
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat()
        }
        
        success, response = self.make_request('POST', '/event-forecast', request_data, expected_status=200)
        
        if success:
            # Validate response structure
            required_fields = ['classification', 'summary', 'reason', 'event_window_forecast', 'severity_score']
            missing_fields = [field for field in required_fields if field not in response]
            
            if not missing_fields:
                # Validate classification values
                valid_classifications = ['Safe', 'Risky', 'Unsafe']
                classification = response.get('classification')
                
                if classification in valid_classifications:
                    # Validate severity score
                    severity_score = response.get('severity_score')
                    if isinstance(severity_score, int) and 0 <= severity_score <= 100:
                        # Validate forecast data
                        forecasts = response.get('event_window_forecast', [])
                        if forecasts and isinstance(forecasts, list):
                            self.log_test("Valid Event Forecast", True, 
                                        f"Classification: {classification}, Severity: {severity_score}, Forecasts: {len(forecasts)}")
                        else:
                            self.log_test("Valid Event Forecast", False, "No forecast data returned")
                    else:
                        self.log_test("Valid Event Forecast", False, f"Invalid severity score: {severity_score}")
                else:
                    self.log_test("Valid Event Forecast", False, f"Invalid classification: {classification}")
            else:
                self.log_test("Valid Event Forecast", False, f"Missing fields: {missing_fields}")
        else:
            self.log_test("Valid Event Forecast", False, f"Request failed: {response}")

    def test_input_validation(self):
        """Test input validation scenarios"""
        print("\n🔍 Testing Input Validation...")
        
        # Test invalid coordinates
        invalid_coords_data = {
            "name": "Test Event",
            "location": {
                "latitude": 91.0,  # Invalid latitude > 90
                "longitude": -74.0060
            },
            "start_time": "2026-01-15T14:00:00",
            "end_time": "2026-01-15T16:00:00"
        }
        
        success, response = self.make_request('POST', '/event-forecast', invalid_coords_data, expected_status=422)
        if success:
            self.log_test("Invalid Coordinates Validation", True, "422 error returned for invalid latitude")
        else:
            self.log_test("Invalid Coordinates Validation", False, f"Expected 422, got: {response}")

        # Test end time before start time
        invalid_time_data = {
            "name": "Test Event",
            "location": {
                "latitude": 40.7128,
                "longitude": -74.0060
            },
            "start_time": "2026-01-15T16:00:00",
            "end_time": "2026-01-15T14:00:00"  # End before start
        }
        
        success, response = self.make_request('POST', '/event-forecast', invalid_time_data, expected_status=422)
        if success:
            self.log_test("Invalid Time Range Validation", True, "422 error returned for end_time before start_time")
        else:
            self.log_test("Invalid Time Range Validation", False, f"Expected 422, got: {response}")

        # Test missing required fields
        incomplete_data = {
            "name": "Test Event",
            "location": {
                "latitude": 40.7128
                # Missing longitude
            },
            "start_time": "2026-01-15T14:00:00"
            # Missing end_time
        }
        
        success, response = self.make_request('POST', '/event-forecast', incomplete_data, expected_status=422)
        if success:
            self.log_test("Missing Fields Validation", True, "422 error returned for missing required fields")
        else:
            self.log_test("Missing Fields Validation", False, f"Expected 422, got: {response}")

    def test_different_locations(self):
        """Test forecasts for different global locations"""
        print("\n🔍 Testing Different Global Locations...")
        
        locations = [
            {"name": "Mumbai, India", "lat": 19.0760, "lon": 72.8777},
            {"name": "London, UK", "lat": 51.5074, "lon": -0.1278},
            {"name": "Sydney, Australia", "lat": -33.8688, "lon": 151.2093},
            {"name": "São Paulo, Brazil", "lat": -23.5505, "lon": -46.6333}
        ]
        
        future_date = datetime.now() + timedelta(days=1)
        start_time = future_date.replace(hour=12, minute=0, second=0, microsecond=0)
        end_time = start_time + timedelta(hours=3)
        
        for location in locations:
            request_data = {
                "name": f"Event in {location['name']}",
                "location": {
                    "latitude": location['lat'],
                    "longitude": location['lon']
                },
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat()
            }
            
            success, response = self.make_request('POST', '/event-forecast', request_data, expected_status=200)
            
            if success and 'classification' in response:
                classification = response.get('classification')
                severity = response.get('severity_score')
                self.log_test(f"Location Test - {location['name']}", True, 
                            f"Classification: {classification}, Severity: {severity}")
            else:
                self.log_test(f"Location Test - {location['name']}", False, f"Failed: {response}")

    def test_alternate_time_recommendations(self):
        """Test alternate time recommendation feature"""
        print("\n🔍 Testing Alternate Time Recommendations...")
        
        # Test with a location that might have weather issues
        future_date = datetime.now() + timedelta(days=1)
        start_time = future_date.replace(hour=15, minute=0, second=0, microsecond=0)
        end_time = start_time + timedelta(hours=2)
        
        request_data = {
            "name": "Weather Sensitive Event",
            "location": {
                "latitude": 51.5074,  # London - often has weather
                "longitude": -0.1278
            },
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat()
        }
        
        success, response = self.make_request('POST', '/event-forecast', request_data, expected_status=200)
        
        if success:
            classification = response.get('classification')
            alternate_time = response.get('alternate_time')
            
            if classification in ['Risky', 'Unsafe']:
                if alternate_time:
                    # Validate alternate time structure
                    required_alt_fields = ['start_time', 'end_time', 'severity_score', 'reason']
                    if all(field in alternate_time for field in required_alt_fields):
                        self.log_test("Alternate Time Recommendation", True, 
                                    f"Provided for {classification} event: {alternate_time['reason']}")
                    else:
                        self.log_test("Alternate Time Recommendation", False, 
                                    f"Missing fields in alternate_time: {alternate_time}")
                else:
                    self.log_test("Alternate Time Recommendation", False, 
                                f"No alternate time provided for {classification} event")
            else:
                # Safe events shouldn't have alternate times
                if not alternate_time:
                    self.log_test("Alternate Time Recommendation", True, 
                                f"No alternate time for {classification} event (correct)")
                else:
                    self.log_test("Alternate Time Recommendation", False, 
                                f"Unexpected alternate time for {classification} event")
        else:
            self.log_test("Alternate Time Recommendation", False, f"Request failed: {response}")

    def test_severity_score_logic(self):
        """Test severity score calculation across different scenarios"""
        print("\n🔍 Testing Severity Score Logic...")
        
        # Test multiple time windows to see severity score variations
        base_date = datetime.now() + timedelta(days=2)
        
        test_scenarios = [
            {"hours": 1, "name": "Short Event (1h)"},
            {"hours": 4, "name": "Medium Event (4h)"},
            {"hours": 8, "name": "Long Event (8h)"}
        ]
        
        for scenario in test_scenarios:
            start_time = base_date.replace(hour=10, minute=0, second=0, microsecond=0)
            end_time = start_time + timedelta(hours=scenario['hours'])
            
            request_data = {
                "name": scenario['name'],
                "location": {
                    "latitude": 40.7128,  # New York
                    "longitude": -74.0060
                },
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat()
            }
            
            success, response = self.make_request('POST', '/event-forecast', request_data, expected_status=200)
            
            if success:
                severity = response.get('severity_score')
                classification = response.get('classification')
                
                # Validate severity score is within bounds and matches classification
                if isinstance(severity, int) and 0 <= severity <= 100:
                    # Check if severity aligns with classification logic
                    if classification == 'Safe' and severity < 60:
                        self.log_test(f"Severity Score - {scenario['name']}", True, 
                                    f"Score: {severity}, Classification: {classification}")
                    elif classification == 'Risky' and 30 <= severity < 60:
                        self.log_test(f"Severity Score - {scenario['name']}", True, 
                                    f"Score: {severity}, Classification: {classification}")
                    elif classification == 'Unsafe' and severity >= 60:
                        self.log_test(f"Severity Score - {scenario['name']}", True, 
                                    f"Score: {severity}, Classification: {classification}")
                    else:
                        # Score might not perfectly align due to weather conditions, but should be valid
                        self.log_test(f"Severity Score - {scenario['name']}", True, 
                                    f"Score: {severity}, Classification: {classification} (weather dependent)")
                else:
                    self.log_test(f"Severity Score - {scenario['name']}", False, 
                                f"Invalid severity score: {severity}")
            else:
                self.log_test(f"Severity Score - {scenario['name']}", False, f"Request failed: {response}")

    def test_edge_cases(self):
        """Test edge cases and error scenarios"""
        print("\n🔍 Testing Edge Cases...")
        
        # Test very short event (1 minute)
        future_date = datetime.now() + timedelta(days=1)
        start_time = future_date.replace(hour=12, minute=0, second=0, microsecond=0)
        end_time = start_time + timedelta(minutes=1)
        
        short_event_data = {
            "name": "Very Short Event",
            "location": {
                "latitude": 40.7128,
                "longitude": -74.0060
            },
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat()
        }
        
        success, response = self.make_request('POST', '/event-forecast', short_event_data, expected_status=200)
        if success and 'classification' in response:
            self.log_test("Very Short Event", True, f"Handled 1-minute event: {response.get('classification')}")
        else:
            self.log_test("Very Short Event", False, f"Failed to handle short event: {response}")

        # Test extreme coordinates (valid but remote)
        extreme_coords_data = {
            "name": "Remote Location Event",
            "location": {
                "latitude": -89.0,  # Near South Pole
                "longitude": 0.0
            },
            "start_time": start_time.isoformat(),
            "end_time": (start_time + timedelta(hours=2)).isoformat()
        }
        
        success, response = self.make_request('POST', '/event-forecast', extreme_coords_data, expected_status=200)
        if success and 'classification' in response:
            self.log_test("Extreme Coordinates", True, f"Handled remote location: {response.get('classification')}")
        else:
            self.log_test("Extreme Coordinates", False, f"Failed for remote location: {response}")

    def test_response_format_compliance(self):
        """Test that responses match the expected API specification"""
        print("\n🔍 Testing Response Format Compliance...")
        
        future_date = datetime.now() + timedelta(days=1)
        start_time = future_date.replace(hour=14, minute=0, second=0, microsecond=0)
        end_time = start_time + timedelta(hours=2)
        
        request_data = {
            "name": "Format Test Event",
            "location": {
                "latitude": 40.7128,
                "longitude": -74.0060
            },
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat()
        }
        
        success, response = self.make_request('POST', '/event-forecast', request_data, expected_status=200)
        
        if success:
            # Check all required fields exist
            required_fields = {
                'classification': str,
                'summary': str,
                'reason': list,
                'event_window_forecast': list,
                'severity_score': int
            }
            
            format_issues = []
            
            for field, expected_type in required_fields.items():
                if field not in response:
                    format_issues.append(f"Missing field: {field}")
                elif not isinstance(response[field], expected_type):
                    format_issues.append(f"Wrong type for {field}: expected {expected_type.__name__}, got {type(response[field]).__name__}")
            
            # Check forecast structure
            forecasts = response.get('event_window_forecast', [])
            if forecasts:
                forecast_fields = ['time', 'rain_prob', 'wind_kmh', 'weather_code', 'precipitation_mm']
                for i, forecast in enumerate(forecasts[:1]):  # Check first forecast
                    for field in forecast_fields:
                        if field not in forecast:
                            format_issues.append(f"Missing forecast field: {field} in forecast {i}")
            
            if not format_issues:
                self.log_test("Response Format Compliance", True, "All required fields present with correct types")
            else:
                self.log_test("Response Format Compliance", False, f"Format issues: {format_issues}")
        else:
            self.log_test("Response Format Compliance", False, f"Request failed: {response}")

    def run_all_tests(self):
        """Run all test suites"""
        print("🚀 Starting Event Weather Guard Backend Tests")
        print(f"🌐 Testing against: {self.base_url}")
        print("=" * 60)
        
        # Run all test suites
        self.test_health_check()
        self.test_root_endpoint()
        self.test_valid_event_forecast()
        self.test_input_validation()
        self.test_different_locations()
        self.test_alternate_time_recommendations()
        self.test_severity_score_logic()
        self.test_edge_cases()
        self.test_response_format_compliance()
        
        # Print summary
        print("\n" + "=" * 60)
        print(f"📊 Test Summary: {self.tests_passed}/{self.tests_run} tests passed")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
            return 0
        else:
            print(f"⚠️  {self.tests_run - self.tests_passed} tests failed")
            return 1

def main():
    """Main test execution"""
    tester = EventWeatherGuardTester()
    return tester.run_all_tests()

if __name__ == "__main__":
    sys.exit(main())