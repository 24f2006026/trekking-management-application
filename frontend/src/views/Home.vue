<script setup>
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'
import { Doughnut, Bar } from 'vue-chartjs'
import { Chart as ChartJS, ArcElement, Tooltip, Legend, CategoryScale, LinearScale, BarElement } from 'chart.js'

ChartJS.register(ArcElement, Tooltip, Legend, CategoryScale, LinearScale, BarElement)

const analytics = ref({ popular_treks: [], monthly_trends: [] })

const popularTrekData = computed(() => ({
  labels: analytics.value.popular_treks.map(item => item.name),
  datasets: [{
    data: analytics.value.popular_treks.map(item => item.participants),
    backgroundColor: ['#198754', '#20c997', '#0d6efd', '#fd7e14']
  }]
}))

const monthlyTrendData = computed(() => ({
  labels: analytics.value.monthly_trends.map(item => item.month),
  datasets: [{
    label: 'Participants',
    data: analytics.value.monthly_trends.map(item => item.participants),
    backgroundColor: '#198754'
  }]
}))

onMounted(async () => {
  try {
    const response = await axios.get('http://localhost:5000/api/public/analytics')
    analytics.value = response.data
  } catch (error) {
    console.error('Failed to load public analytics', error)
  }
})
</script>

<template>
  <div class="hero-section">
    <div class="container py-5">
      <div class="row align-items-center g-4">
        <div class="col-lg-7">
          <h1 class="display-5 fw-bold text-success">Plan your next trek with confidence</h1>
          <p class="lead text-muted mt-3">
            Discover scenic trails, manage bookings, and track every adventure from a single platform.
          </p>
          <div class="d-flex gap-2 flex-wrap mt-4">
            <router-link to="/signup" class="btn btn-success btn-lg">Join Now</router-link>
            <router-link to="/login" class="btn btn-outline-success btn-lg">Login</router-link>
          </div>
        </div>
        <div class="col-lg-5">
          <div class="card shadow border-0 rounded-4">
            <div class="card-body p-4">
              <h5 class="fw-bold mb-3">Why TrekHub?</h5>
              <ul class="list-unstyled mb-0">
                <li class="mb-2">✔ Browse available treks</li>
                <li class="mb-2">✔ Secure booking and history</li>
                <li class="mb-2">✔ Admin and staff management tools</li>
              </ul>
            </div>
          </div>
        </div>
      </div>

      <div class="row g-3 mt-3">
        <div class="col-lg-6">
          <div class="card shadow-sm p-3 h-100">
            <h5 class="fw-bold mb-3">Popular Treks</h5>
            <div class="chart-wrap">
              <Doughnut :data="popularTrekData" :options="{ responsive: true, maintainAspectRatio: false }" />
            </div>
          </div>
        </div>
        <div class="col-lg-6">
          <div class="card shadow-sm p-3 h-100">
            <h5 class="fw-bold mb-3">Monthly Participation</h5>
            <div class="chart-wrap">
              <Bar :data="monthlyTrendData" :options="{ responsive: true, maintainAspectRatio: false }" />
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.hero-section {
  min-height: 100vh;
  display: flex;
  align-items: center;
  background: linear-gradient(120deg, #f7fff8 0%, #e7f7eb 100%);
  padding: 2rem 0;
}

.chart-wrap {
  position: relative;
  min-height: 260px;
}
</style>
