import { defineStore } from 'pinia'
import axios from "axios"
import { ref } from 'vue'

export const useSchedulesStore = defineStore('schedules', () => {
    const courses = ref([])
    const termCode = ref("202640")
    const primary = ref("earliest_end_time")
    const secondary = ref([])
    const schedules = ref([])
    const currentIndex = ref(0)
    const loading = ref(false)
    const error = ref(null)
    const limit = ref(20)

    async function fetchSchedules() {

        loading.value = true
        error.value = null
        try {
            const response = await axios.post('/api/schedule', {
                courses: courses.value,
                term_code: termCode.value,
                primary: primary.value,
                secondary: secondary.value,
                limit: limit.value
            })
            schedules.value = response.data["schedules"]
            currentIndex.value = 0
        } catch(e) {
            const detail = e.response?.data?.detail
            if(Array.isArray(detail)) {
                error.value = detail.map(d => d.msg).join(', ')
            } else {
                error.value = detail || (e.response ? "The local server could not complete the request." : "Cannot reach the local server. Start the app with npm run dev from the repository root.")
            }

        } finally {
            loading.value = false
        }

    }

    return {
        courses,
        termCode,
        primary,
        secondary,
        schedules,
        currentIndex,
        loading,
        error,
        limit,
        fetchSchedules
    }
})


