import java.io.*;
import java.net.*;

public class server {
    public static void main(String[] args) throws Exception {
        ServerSocket server = new ServerSocket(8080);
        Socket socket = server.accept();

        BufferedReader in = new BufferedReader(
            new InputStreamReader(socket.getInputStream())
        );

        String input = in.readLine();

        if (input != null) {
            FileWriter fw = new FileWriter("data.txt", true);
            fw.write(input + "\n");
            fw.close();

            // Run the python script in a separate thread to avoid blocking
            Thread sentimentThread = new Thread(() -> {
                try {
                    Runtime.getRuntime().exec("python sentiment.py " + input);
                } catch (IOException e) {
                    System.out.println("Error running sentiment.py: " + e.getMessage());
                }
            });
            sentimentThread.start();

            // Run the process command in a separate thread to avoid blocking
            Thread processThread = new Thread(() -> {
                try {
                    Runtime.getRuntime().exec("process " + input);
                } catch (IOException e) {
                    System.out.println("Error running process: " + e.getMessage());
                }
            });
            processThread.start();
        }

        // Close the socket and server after a short delay to allow the threads to finish
        Thread.sleep(1000);
        server.close();
        socket.close();
    }
}