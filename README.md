# Event Weather Guard

**"Will It Rain During My Event?"**

A backend service that analyzes weather forecasts and determines whether an outdoor event is safe to proceed, risky, or unsafe due to weather conditions.

---

## Features

- **Weather Risk Classification**: Classifies events as Safe, Risky, or Unsafe
- **Severity Score**: Provides a 0-100 numeric score indicating weather severity
- **Alternate Time Recommendation**: Suggests better time windows within 24 hours for risky/unsafe events
- **Detailed Forecast**: Returns hourly weather data for the event window
- **Explainable Decisions**: Provides clear reasons for each classification

---

## Weather Classification Rules

### ❌ Unsafe
- **Thunderstorm forecast** (WMO codes: 95, 96, 99)
- **Heavy rain predicted** (WMO codes: 65, 67, 81, 82)
- Severity score: 60-100

### ⚠️ Risky
- **Rain probability > 60%** during any hour of the event
- No thunderstorms or heavy rain
- Severity score: 30-59

### ✅ Safe
- None of the above conditions apply
- Severity score: 0-29

### Severity Score Calculation
The severity score (0-100) is calculated based on:
- **Thunderstorms**: +50 points per occurrence
- **Heavy rain**: +40 points per occurrence
- **High rain probability (>60%)**: +15 points per hour
- **High wind speed (>30 km/h)**: +10 points per hour
- Score is capped at 100

---

## Setup Instructions

### Prerequisites
- Python 3.9+
- pip or poetry

### Installation

1. **Clone the repository**
```bash
git clone <repository-url>
cd event-weather-guard
```

2. **Install dependencies**
```bash
cd backend
pip install -r requirements.txt
```

3. **Configure environment (optional)**
```bash
cp .env.example .env
# Edit .env if needed (CORS settings, etc.)
```

4. **Start the server**
```bash
uvicorn server:app --host 0.0.0.0 --port 8001 --reload
```

The API will be available at `http://localhost:8001`

---

## API Usage

### Endpoint: `POST /api/event-forecast`

Generate a weather advisory for an outdoor event.

#### Request Body
```json
{
  "name": "Football Match",
  "location": {
    "latitude": 19.0760,
    "longitude": 72.8777
  },
  "start_time": "2026-01-10T17:00:00",
  "end_time": "2026-01-10T19:00:00"
}
```

#### Response
```json
{
  "classification": "Risky",
  "summary": "Weather conditions pose some risks, caution advised",
  "reason": [
    "Rain probability is 70% at 17:00",
    "Wind speed is 30 km/h at 17:00"
  ],
  "event_window_forecast": [
    {
      "time": "17:00",
      "rain_prob": 70,
      "wind_kmh": 30,
      "weather_code": 61,
      "precipitation_mm": 2.5
    },
    {
      "time": "18:00",
      "rain_prob": 40,
      "wind_kmh": 15,
      "weather_code": 3,
      "precipitation_mm": 0.5
    }
  ],
  "severity_score": 35,
  "alternate_time": {
    "start_time": "2026-01-10T20:00:00",
    "end_time": "2026-01-10T22:00:00",
    "severity_score": 10,
    "reason": "Minimal weather concerns"
  }
}
```

### Example cURL Commands

#### Test with current date (adjust date to future):
```bash
curl -X POST "http://localhost:8001/api/event-forecast" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Marathon Race",
    "location": {
      "latitude": 40.7128,
      "longitude": -74.0060
    },
    "start_time": "2026-01-15T08:00:00",
    "end_time": "2026-01-15T12:00:00"
  }'
```

#### Test with Mumbai location:
```bash
curl -X POST "http://localhost:8001/api/event-forecast" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Outdoor Concert",
    "location": {
      "latitude": 19.0760,
      "longitude": 72.8777
    },
    "start_time": "2026-01-20T18:00:00",
    "end_time": "2026-01-20T22:00:00"
  }'
```

#### Health Check:
```bash
curl http://localhost:8001/api/health
```

---

## API Documentation

Once the server is running, interactive API documentation is available at:
- **Swagger UI**: http://localhost:8001/docs
- **ReDoc**: http://localhost:8001/redoc

---

## External Integration

### OpenMeteo API

This service uses the [Open-Meteo API](https://open-meteo.com/) for weather forecast data:
- **No API key required** - Free and open access
- **Hourly forecasts** with detailed weather parameters
- **WMO Weather Codes** for standardized weather conditions
- **Global coverage** with automatic timezone handling

#### Weather Parameters Used:
- `temperature_2m`: Temperature at 2 meters
- `precipitation_probability`: Chance of rain (0-100%)
- `precipitation`: Actual rainfall in mm
- `weather_code`: WMO weather interpretation code
- `wind_speed_10m`: Wind speed at 10 meters in km/h

---

## Design Decisions & Trade-offs

### Key Assumptions
1. **Time Window**: Events are assumed to be outdoor activities where weather significantly impacts safety
2. **Forecast Reliability**: OpenMeteo provides reliable forecasts up to 7 days in advance
3. **Risk Tolerance**: Classification rules favor safety over convenience
4. **No Persistence**: Event data is not stored (stateless API)

### Trade-offs
1. **Simplicity vs. Complexity**
   - Chose deterministic rules over ML models for transparency and explainability
   - Rules can be easily adjusted based on event type or regional requirements

2. **Response Time vs. Data Freshness**
   - Direct API calls ensure fresh data but add latency (~500ms)
   - No caching implemented to avoid stale forecasts

3. **Alternate Time Window**
   - Limited to 24-hour search window for practical event rescheduling
   - Uses same event duration for consistency

4. **Weather Parameters**
   - Focused on rain and thunderstorms as primary risk factors
   - Wind speed included for completeness
   - Temperature and visibility not included in classification (can be added)

### Edge Cases Handled
1. **Invalid time ranges**: Validates end_time > start_time
2. **Past dates**: API accepts any date, returns historical data if available
3. **Invalid coordinates**: Validated by Pydantic (-90 to 90 lat, -180 to 180 lon)
4. **Missing forecast data**: Returns 400 error with clear message
5. **API unavailability**: Returns 503 error, suggests retry
6. **Timezone handling**: Uses 'auto' timezone from OpenMeteo based on coordinates

---

## Project Structure

```
event-weather-guard/
├── backend/
│   ├── server.py           # Main FastAPI application
│   ├── requirements.txt    # Python dependencies
│   └── .env               # Environment configuration
├── README.md              # This file
└── tests/                 # Test directory (optional)
```

---

## Technology Stack

- **Framework**: FastAPI (high-performance async API framework)
- **HTTP Client**: httpx (async HTTP requests)
- **Validation**: Pydantic (data validation and serialization)
- **Weather API**: Open-Meteo (free weather forecast data)
- **Python**: 3.9+

---

## Testing

The service can be tested using:
1. **cURL commands** (see examples above)
2. **Postman/Insomnia** (import from Swagger UI)
3. **Python requests library**
4. **Interactive Swagger UI** at `/docs`

---

## Future Enhancements

1. **Event Type Profiles**: Different risk thresholds for different event types (sports, concerts, weddings)
2. **Multi-day Events**: Support for events spanning multiple days
3. **Historical Analysis**: Compare forecast accuracy with actual weather
4. **User Preferences**: Customizable risk tolerance levels
5. **Webhook Notifications**: Alert organizers of weather changes
6. **Multiple Weather Sources**: Aggregate data from multiple APIs for better accuracy

---

## License

MIT License

---

## Support

For issues or questions, please open an issue in the repository.
