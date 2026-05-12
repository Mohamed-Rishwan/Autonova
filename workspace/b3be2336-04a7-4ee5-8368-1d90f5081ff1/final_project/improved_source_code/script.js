export async function submitFeedback() {
    let name = document.getElementById("name");
    let feedback = document.getElementById("feedback");
    let output = document.getElementById("output");

    let nameValue = name ? name.value : '';
    let feedbackValue = feedback ? feedback.value : '';

    if (output) {
        output.innerHTML = "User: " + nameValue + "<br>" + feedbackValue;
    }

    try {
        await fetch("http://localhost:8080", {
            method: "POST",
            body: JSON.stringify({ name: nameValue, feedback: feedbackValue })
        });
    } catch (error) {
        // Handle fetch error
        return;
    }
}