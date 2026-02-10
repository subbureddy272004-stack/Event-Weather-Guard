from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, validator
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import httpx
from enum import Enum


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI(title="Event Weather Guard", description="Weather risk assessment for outdoor events")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Enums
class WeatherClassification(str, Enum):
    SAFE = "Safe"
    RISKY = "Risky"
    UNSAFE = "Unsafe"


# Define Models
class Location(BaseModel):
    latitude: float = Field(..., ge=-90, le=90, description="Latitude coordinate")
    longitude: float = Field(..., ge=-180, le=180, description="Longitude coordinate")


class EventForecastRequest(BaseModel):
    name: str = Field(..., description="Name of the event")
    location: Location
    start_time: datetime = Field(..., description="Event start time in ISO format")
    end_time: datetime = Field(..., description="Event end time in ISO format")

    @validator('end_time')
    def end_after_start(cls, v, values):
        if 'start_time' in values and v <= values['start_time']:
            raise ValueError('end_time must be after start_time')
        return v


class HourlyForecast(BaseModel):
    time: str
    rain_prob: int = Field(..., description="Rain probability percentage")
    wind_kmh: float = Field(..., description="Wind speed in km/h")
    weather_code: int = Field(..., description="WMO Weather code")
    precipitation_mm: float = Field(..., description="Precipitation in mm")


class AlternateTimeWindow(BaseModel):
    start_time: str
    end_time: str
    severity_score: int
    reason: str


class EventForecastResponse(BaseModel):
    classification: WeatherClassification
    summary: str
    reason: List[str]
    event_window_forecast: List[HourlyForecast]
    severity_score: int = Field(..., ge=0, le=100, description="Weather severity score (0=perfect, 100=extreme danger)")
    alternate_time: Optional[AlternateTimeWindow] = None


# Weather Service
class WeatherService:
    BASE_URL = "https://api.open-meteo.com/v1/forecast"
    
    # WMO Weather interpretation codes
    # https://open-meteo.com/en/docs
    THUNDERSTORM_CODES = {95, 96, 99}  # Thunderstorm codes
    HEAVY_RAIN_CODES = {65, 67, 81, 82}  # Heavy rain codes
    RAIN_CODES = {51, 53, 55, 61, 63, 65, 66, 67, 80, 81, 82}  # All rain codes
    
    @staticmethod
    async def fetch_weather_data(lat: float, lon: float, start_time: datetime, end_time: datetime):
        """Fetch hourly weather forecast from OpenMeteo API"""
        # OpenMeteo requires dates in YYYY-MM-DD format
        start_date = start_time.date().isoformat()
        # Add buffer to get alternate time recommendations
        end_date = (end_time.date() + timedelta(days=1)).isoformat()
        
        params = {
            "latitude": lat,
            "longitude": lon,
            "start_date": start_date,
            "end_date": end_date,
            "hourly": "temperature_2m,precipitation_probability,precipitation,weather_code,wind_speed_10m",
            "timezone": "auto"
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(WeatherService.BASE_URL, params=params)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Failed to fetch weather data: {e}")
            raise HTTPException(status_code=503, detail="Weather service unavailable")
    
    @staticmethod
    def parse_hourly_forecast(weather_data: dict, start_time: datetime, end_time: datetime) -> List[HourlyForecast]:
        """Parse hourly weather data for the event time window"""
        hourly = weather_data.get("hourly", {})
        times = hourly.get("time", [])
        rain_probs = hourly.get("precipitation_probability", [])
        wind_speeds = hourly.get("wind_speed_10m", [])
        weather_codes = hourly.get("weather_code", [])
        precipitation = hourly.get("precipitation", [])
        
        forecasts = []
        for i, time_str in enumerate(times):
            time_obj = datetime.fromisoformat(time_str)
            # Filter for event time window
            if start_time <= time_obj <= end_time:
                forecasts.append(HourlyForecast(
                    time=time_obj.strftime("%H:%M"),
                    rain_prob=rain_probs[i] if rain_probs[i] is not None else 0,
                    wind_kmh=wind_speeds[i] if wind_speeds[i] is not None else 0,
                    weather_code=weather_codes[i] if weather_codes[i] is not None else 0,
                    precipitation_mm=precipitation[i] if precipitation[i] is not None else 0
                ))
        
        return forecasts
    
    @staticmethod
    def classify_weather(forecasts: List[HourlyForecast]) -> tuple[WeatherClassification, List[str], int]:
        """Classify weather risk based on forecast data"""
        reasons = []
        severity_points = 0
        
        # Check for thunderstorms
        thunderstorm_hours = [f for f in forecasts if f.weather_code in WeatherService.THUNDERSTORM_CODES]
        if thunderstorm_hours:
            reasons.append(f"Thunderstorm forecast at {', '.join([h.time for h in thunderstorm_hours])}")
            severity_points += 50
        
        # Check for heavy rain
        heavy_rain_hours = [f for f in forecasts if f.weather_code in WeatherService.HEAVY_RAIN_CODES]
        if heavy_rain_hours:
            reasons.append(f"Heavy rain predicted at {', '.join([h.time for h in heavy_rain_hours])}")
            severity_points += 40
        
        # Check for high rain probability
        high_rain_prob = [f for f in forecasts if f.rain_prob > 60]
        if high_rain_prob:
            for forecast in high_rain_prob:
                reasons.append(f"Rain probability is {forecast.rain_prob}% at {forecast.time}")
            severity_points += len(high_rain_prob) * 15
        
        # Check wind speed
        high_wind = [f for f in forecasts if f.wind_kmh > 30]
        if high_wind:
            for forecast in high_wind:
                reasons.append(f"Wind speed is {forecast.wind_kmh} km/h at {forecast.time}")
            severity_points += len(high_wind) * 10
        
        # Cap severity at 100
        severity_score = min(severity_points, 100)
        
        # Determine classification
        if thunderstorm_hours or heavy_rain_hours:
            return WeatherClassification.UNSAFE, reasons, severity_score
        elif high_rain_prob:
            return WeatherClassification.RISKY, reasons, severity_score
        else:
            return WeatherClassification.SAFE, reasons if reasons else ["No significant weather concerns"], severity_score
    
    @staticmethod
    def find_alternate_time(weather_data: dict, event_duration_hours: float, original_start: datetime) -> Optional[AlternateTimeWindow]:
        """Find a better time window within the next 24 hours"""
        hourly = weather_data.get("hourly", {})
        times = hourly.get("time", [])
        rain_probs = hourly.get("precipitation_probability", [])
        weather_codes = hourly.get("weather_code", [])
        wind_speeds = hourly.get("wind_speed_10m", [])
        
        best_window = None
        best_score = float('inf')
        
        # Search within 24 hours from original start
        search_end = original_start + timedelta(hours=24)
        
        for i in range(len(times)):
            window_start = datetime.fromisoformat(times[i])
            
            # Skip if outside search window or before original start
            if window_start < original_start or window_start > search_end:
                continue
            
            # Calculate window end
            window_end_idx = i + int(event_duration_hours)
            if window_end_idx >= len(times):
                break
            
            # Calculate severity for this window
            window_score = 0
            window_reasons = []
            
            for j in range(i, min(window_end_idx + 1, len(times))):
                # Thunderstorm check
                if weather_codes[j] in WeatherService.THUNDERSTORM_CODES:
                    window_score += 50
                # Heavy rain check
                elif weather_codes[j] in WeatherService.HEAVY_RAIN_CODES:
                    window_score += 40
                # Rain probability
                if rain_probs[j] and rain_probs[j] > 60:
                    window_score += 15
                # Wind
                if wind_speeds[j] and wind_speeds[j] > 30:
                    window_score += 10
            
            window_score = min(window_score, 100)
            
            # Update best window if this is better
            if window_score < best_score:
                best_score = window_score
                window_end = datetime.fromisoformat(times[min(window_end_idx, len(times) - 1)])
                
                if window_score == 0:
                    reason = "Clear weather conditions expected"
                elif window_score < 30:
                    reason = "Minimal weather concerns"
                elif window_score < 60:
                    reason = "Moderate weather conditions"
                else:
                    reason = "Still some weather concerns"
                
                best_window = AlternateTimeWindow(
                    start_time=window_start.isoformat(),
                    end_time=window_end.isoformat(),
                    severity_score=window_score,
                    reason=reason
                )
        
        return best_window


# API Routes
@api_router.get("/")
async def root():
    return {
        "service": "Event Weather Guard",
        "description": "Weather risk assessment for outdoor events",
        "version": "1.0.0"
    }


@api_router.post("/event-forecast", response_model=EventForecastResponse)
async def create_event_forecast(request: EventForecastRequest):
    """
    Generate weather advisory for an event.
    
    Classifies event weather risk as Safe, Risky, or Unsafe based on:
    - Thunderstorm forecasts (Unsafe)
    - Heavy rain predictions (Unsafe)
    - Rain probability > 60% (Risky)
    
    Also provides:
    - Severity score (0-100)
    - Alternate time recommendation if current time is Risky or Unsafe
    """
    try:
        # Fetch weather data
        weather_data = await WeatherService.fetch_weather_data(
            request.location.latitude,
            request.location.longitude,
            request.start_time,
            request.end_time
        )
        
        # Parse hourly forecast for event window
        forecasts = WeatherService.parse_hourly_forecast(
            weather_data,
            request.start_time,
            request.end_time
        )
        
        if not forecasts:
            raise HTTPException(status_code=400, detail="No forecast data available for the specified time window")
        
        # Classify weather
        classification, reasons, severity_score = WeatherService.classify_weather(forecasts)
        
        # Generate summary
        if classification == WeatherClassification.SAFE:
            summary = "Weather conditions are favorable for the event"
        elif classification == WeatherClassification.RISKY:
            summary = "Weather conditions pose some risks, caution advised"
        else:
            summary = "Weather conditions are unsafe for outdoor activities"
        
        # Find alternate time if risky or unsafe
        alternate_time = None
        if classification in [WeatherClassification.RISKY, WeatherClassification.UNSAFE]:
            event_duration = (request.end_time - request.start_time).total_seconds() / 3600
            alternate_time = WeatherService.find_alternate_time(
                weather_data,
                event_duration,
                request.start_time
            )
        
        return EventForecastResponse(
            classification=classification,
            summary=summary,
            reason=reasons,
            event_window_forecast=forecasts,
            severity_score=severity_score,
            alternate_time=alternate_time
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing event forecast: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Health check endpoint
@api_router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "Event Weather Guard"}


# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
