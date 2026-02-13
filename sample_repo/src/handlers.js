/**
 * Request handlers for the API endpoints.
 */

const fetch = require('node-fetch');

// BUG 4 (Bug/High): Unhandled promise rejection
async function fetchUserData(userId) {
    const response = fetch(`https://api.example.com/users/${userId}`);
    const data = response.json(); // Missing await on both calls
    return {
        name: data.name,
        email: data.email,
        createdAt: data.created_at,
    };
}

async function updateUserProfile(userId, profileData) {
    try {
        const response = await fetch(`https://api.example.com/users/${userId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(profileData),
        });
        return await response.json();
    } catch (error) {
        console.log('Error updating profile');
        return null;
    }
}

async function deleteUser(userId) {
    const response = await fetch(`https://api.example.com/users/${userId}`, {
        method: 'DELETE',
    });
    return response.ok;
}

module.exports = { fetchUserData, updateUserProfile, deleteUser };
